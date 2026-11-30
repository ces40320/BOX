"""OpenSim pipeline runner (ExtLoad / IK / BK / ID / SO / JR).

Run from ``Codes/c_Run_Tools``. Per subject, execution is phased so
kinematics, ``chest_wrap_geometry_fitting``, HeavyHand model build,
and ID finish before SO/JR:

  Phase 1: ExtLoad + IK + BK (``SUB{n}_Scaled.osim``)
  Phase 2: ``chest_wrap_geometry_fitting`` (all valid subject IK trials →
           ``SUB{n}_ChestFix.osim``) + ``HeavyHand`` osim build from ChestFix
  Phase 3: ID (HeavyHand only; with Phase 1 BK ready, RiCTO can run immediately)
  Phase 4: SO + JR (using ``SUB{n}_ChestFix.osim`` / HeavyHand osim)
  Phase 5: Automatic early-window retry (``0.05 s`` start + ``0.01–0.04 s``
           padding) for SO initial muscle-fiber equilibrium failures
           (disable with ``--no-early-retry``).

CLI examples::

    # Plan only (no writes / no AnalyzeTool)
    python run_opensim_pipeline.py --namecode 260306_KTY --condition 7kg_10bpm --dry-run

    # Default tools (extload,ik), one subject / condition / few segments
    python run_opensim_pipeline.py --namecode 260306_KTY --condition 7kg_10bpm --segments 1AB,1BC,1CA

    # Full analyze chain with skip + parallel segment workers
    python run_opensim_pipeline.py --namecode 260519_SHY --condition 7kg_10bpm --tools extload,ik,id,so,bk,jr --workers 4 --skip-existing

    # Restrict apps; write SETUP XMLs only for so/jr (no AnalyzeTool run)
    python run_opensim_pipeline.py --namecode 260306_KTY --condition 7kg_10bpm --tools extload,so,jr --apps preRiCTO,postRiCTO --no-run-so --no-run-jr

    # Multiple subjects / conditions; omit --namecode or --condition for "all"
    python run_opensim_pipeline.py --namecode 260306_KTY,260519_SHY --condition 7kg_10bpm,10kg_10bpm --tools ik,so --workers 0

    # BK IK binding + AnalyzeTool log-stall timeout (seconds; 0 disables)
    python run_opensim_pipeline.py --namecode 260306_KTY --tools bk,jr --bk-ik-app MeasuredEHF --tool-timeout 300
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from types import SimpleNamespace


THIS_DIR = os.path.dirname(os.path.abspath(__file__))
CODES_DIR = os.path.dirname(THIS_DIR)
if CODES_DIR not in sys.path:
    sys.path.append(CODES_DIR)

from SUB_Info import subjects
from PATH_RULE import ResultPaths
from opensim_pipeline_handlers import (
    prepare_bk_setup,
    prepare_extload_setup,
    prepare_id_setup,
    prepare_jr_setup,
    prepare_so_setup,
    run_bk,
    run_id,
    run_ik,
    run_jr,
    run_so,
)
from pipeline_rules import (
    DEFAULT_ANALYZE_TIMEOUT_S,
    ID_APP,
    ik_suffix,
    jr_suffixes,
    resolve_model_path,
)
from UPDATE_pipeline_progress import (
    prune_resolved_troubles,
    record_trouble,
    refresh_progress_sheet,
    sub_number_for_namecode,
)


VALID_TOOLS: tuple[str, ...] = ("extload", "ik", "bk", "id", "so", "jr")
# Tools that iterate the selected app list. ID is excluded — HeavyHand only.
_APP_LOOP_TOOLS: tuple[str, ...] = ("extload", "ik", "so", "jr")
_PHASE1_TOOLS: tuple[str, ...] = ("extload", "ik", "bk")
_DYNAMICS_TOOLS: tuple[str, ...] = ("id", "so", "jr")
_PHASE4_TOOLS: tuple[str, ...] = ("so", "jr")


def _log(msg: str) -> None:
    """Print and flush immediately so Jupyter / subprocess streaming can show progress."""
    print(msg, flush=True)


def _parse_csv(raw: str | None) -> list[str] | None:
    """Comma-separated tokens, or None when the flag was omitted (→ full list)."""
    if raw is None:
        return None
    return [t.strip() for t in raw.split(",") if t.strip()]


def _parse_tools(raw_tools: str) -> list[str]:
    tools = [t.strip().lower() for t in raw_tools.split(",") if t.strip()]
    unknown = [t for t in tools if t not in VALID_TOOLS]
    if unknown:
        raise ValueError(
            f"Unknown tool(s): {unknown}. Valid tools: {list(VALID_TOOLS)}"
        )
    # Preserve canonical execution order regardless of user input order.
    return [t for t in VALID_TOOLS if t in tools]


def _pick_namecodes(raw: str | None) -> list[str]:
    """Resolve --namecode. Omitted → all SUB_Info subjects (dict order)."""
    all_codes = list(subjects.keys())
    selected = _parse_csv(raw)
    if selected is None:
        return all_codes
    unknown = [c for c in selected if c not in subjects]
    if unknown:
        raise KeyError(
            f"Unknown namecode(s): {unknown}. Available: {all_codes}"
        )
    return selected


def _pick_conditions(namecode: str, raw: str | None) -> list[str]:
    """Resolve --condition for one subject. Omitted → all of that subject's conditions."""
    cond_keys = list(subjects[namecode]["conditions"].keys())
    selected = _parse_csv(raw)
    if selected is None:
        return cond_keys
    unknown = [c for c in selected if c not in cond_keys]
    if unknown:
        raise KeyError(
            f"Unknown condition(s) for {namecode}: {unknown}. "
            f"Available: {cond_keys}"
        )
    return selected


def _pick_apps(cp, raw_apps: str | None) -> list[str]:
    if raw_apps:
        selected = [a.strip() for a in raw_apps.split(",") if a.strip()]
        unknown = [a for a in selected if a not in cp.apps]
        if unknown:
            raise ValueError(f"Unknown apps: {unknown}. Available: {cp.apps}")
        return selected
    return list(cp.apps)


def _pick_segments(cp, raw_segments: str | None) -> list[str]:
    # PATH_RULE currently exposes this list as all_sections() but values are segment labels (e.g., 1AB, 1BC).
    all_segments = cp.all_sections()
    if raw_segments:
        selected = [s.strip() for s in raw_segments.split(",") if s.strip()]
        unknown = [s for s in selected if s not in all_segments]
        if unknown:
            raise ValueError(f"Unknown segments: {unknown}. Available sample: {all_segments[:10]}")
        return selected
    return all_segments


def _run_flags_from_args(args) -> dict:
    """Plain dict for spawn-safe worker payloads (no argparse.Namespace)."""
    return {
        "dry_run": bool(args.dry_run),
        "skip_existing": bool(args.skip_existing),
        "extload_template": args.extload_template,
        "ik_template_default": args.ik_template_default,
        "ik_template_addbox": args.ik_template_addbox,
        "bk_ik_app": args.bk_ik_app,
        "no_run_so": bool(args.no_run_so),
        "no_run_bk": bool(args.no_run_bk),
        "no_run_jr": bool(args.no_run_jr),
        "no_run_id": bool(args.no_run_id),
        "tool_timeout": args.tool_timeout,
    }


def _canonical_result_paths(cp, seg: str, tool: str, app: str | None) -> list[str]:
    """Paths that must exist for ``--skip-existing`` to skip this tool step.

    For analyze tools this is the canonical ``.mot`` / ``.sto`` output.
    ExtLoad is special: this pipeline only *writes* the SETUP XML (the
    ``.mot`` is experimental input from ``a_Get_Exp_Data``). Skipping when
    the ``.mot`` exists would leave SO/JR pointing at a missing ExtLoad
    SETUP and cause mass AnalyzeTool failures — so ExtLoad skips on the
    SETUP XML instead.
    """
    tool = tool.lower()
    if tool == "extload":
        if app is None:
            raise ValueError("extload requires app")
        return [cp.setup_extload_path(seg, app)]
    if tool == "ik":
        if app is None:
            raise ValueError("ik requires app")
        return [cp.ik_path(seg, ik_suffix(app))]
    if tool == "id":
        if app is None:
            raise ValueError("id requires app")
        return [cp.id_path(seg, app)]
    if tool == "so":
        if app is None:
            raise ValueError("so requires app")
        return [cp.so_path(seg, app, "force")]
    if tool == "bk":
        return [cp.bk_path(seg, "pos_global")]
    if tool == "jr":
        if app is None:
            raise ValueError("jr requires app")
        return [cp.jr_path(seg, app, sfx) for sfx in jr_suffixes(app)]
    raise ValueError(f"Unknown tool for skip check: {tool!r}")


def _try_skip_existing(*, cp, seg: str, tool: str, app: str | None,
                       args) -> bool:
    """If ``--skip-existing`` and all canonical results exist, log and return True."""
    if not getattr(args, "skip_existing", False):
        return False
    paths = _canonical_result_paths(cp, seg, tool, app)
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        return False
    app_tag = f"  app={app}" if app is not None else ""
    shown = ", ".join(os.path.basename(p) for p in paths)
    _log(f"[SKIP] seg={seg}  tool={tool}{app_tag}  "
         f"(exists: {shown})")
    return True


def _resolve_workers(requested: int, n_tasks: int) -> int:
    """``0`` → cpu_count; always clamp to ``[1, n_tasks]``."""
    if n_tasks <= 0:
        return 1
    if requested == 0:
        requested = os.cpu_count() or 1
    return max(1, min(int(requested), n_tasks))


def _print_structure_validation_sample(rp, cp, apps: list[str],
                                       segments: list[str]) -> None:
    sample_seg = segments[0]
    sample_app = apps[0]
    sample_section = cp.seg_to_section(sample_seg)
    sample_ik_model = resolve_model_path(rp, cp.cond, sample_app, "ik",
                                         must_exist=False)
    sample_id_model = resolve_model_path(rp, cp.cond, ID_APP, "id",
                                         must_exist=False)
    sample_so_model = resolve_model_path(rp, cp.cond, sample_app, "so",
                                         must_exist=False)
    sample_jr_model = resolve_model_path(rp, cp.cond, sample_app, "jr",
                                         must_exist=False)
    print("\n[Structure Validation - Sample]", flush=True)
    print(f"  condition   : {cp.cond}", flush=True)
    print(f"  section     : {sample_section}", flush=True)
    print(f"  segment     : {sample_seg}", flush=True)
    print(f"  app         : {sample_app}", flush=True)
    print(f"  markers     : {cp.markers_dir(sample_section)}", flush=True)
    print(f"  extload dir : {cp.extload_dir(sample_section)}", flush=True)
    print(f"  ik dir      : {cp.ik_dir(sample_section)}", flush=True)
    print(f"  id dir      : {cp.id_dir(sample_section, ID_APP)}  "
          f"(HeavyHand only)", flush=True)
    print(f"  bk dir      : {cp.bk_dir(sample_section)}", flush=True)
    print(f"  so dir      : {cp.so_dir(sample_section, sample_app)}", flush=True)
    print(f"  jr dir      : {cp.jr_dir(sample_section, sample_app)}", flush=True)
    print(f"  trc_path    : {cp.trc_path(sample_seg)}", flush=True)
    print(f"  ext_xml     : {cp.setup_extload_path(sample_seg, sample_app)}", flush=True)
    print(f"  ik_xml      : {cp.setup_ik_path(sample_seg)}", flush=True)
    print(f"  id_xml      : {cp.setup_id_path(sample_seg, ID_APP)}  "
          f"(HeavyHand only)", flush=True)
    print(f"  bk_xml      : {cp.setup_bk_path(sample_seg)}", flush=True)
    print(f"  so_xml      : {cp.setup_so_path(sample_seg, sample_app)}", flush=True)
    for sfx in jr_suffixes(sample_app):
        tag = sfx if sfx else "child"
        print(f"  jr_xml[{tag}] : {cp.setup_jr_path(sample_seg, sample_app, sfx)}",
              flush=True)
    print(f"  model(ik)   : {os.path.basename(sample_ik_model)}", flush=True)
    print(f"  model(id)   : {os.path.basename(sample_id_model)}  "
          f"({ID_APP})", flush=True)
    print(f"  model(so)   : {os.path.basename(sample_so_model)}", flush=True)
    print(f"  model(jr)   : {os.path.basename(sample_jr_model)}", flush=True)
    print( "  (reserve/residual/torque actuators are baked into the above "
           "osim files by Codes/b_Build_Model/add_reserve_actuators.py)",
           flush=True)


def _run_extload(*, cp, seg, app, args):
    if _try_skip_existing(cp=cp, seg=seg, tool="extload", app=app, args=args):
        return
    _log(f"[RUN ] seg={seg}  tool=extload  app={app}")
    ext_path = prepare_extload_setup(
        cp=cp, seg=seg, app=app,
        extload_template_path=args.extload_template,
        dry_run=args.dry_run,
    )
    _log(f"[DONE] seg={seg}  tool=extload  app={app}  -> {ext_path}")


def _run_ik(*, cp, rp, seg, app, args, condition):
    if _try_skip_existing(cp=cp, seg=seg, tool="ik", app=app, args=args):
        return
    ik_model = resolve_model_path(rp, condition, app, "ik",
                                  must_exist=not args.dry_run)
    _log(f"[RUN ] seg={seg}  tool=ik  app={app}  "
         f"model={os.path.basename(ik_model)}")
    ik_path = run_ik(
        cp=cp, rp=rp, seg=seg, app=app,
        ik_template_default=args.ik_template_default,
        ik_template_addbox=args.ik_template_addbox,
        dry_run=args.dry_run,
    )
    _log(f"[DONE] seg={seg}  tool=ik  app={app}  -> {ik_path}")


def _run_id(*, cp, rp, seg, app, args, condition):
    if _try_skip_existing(cp=cp, seg=seg, tool="id", app=app, args=args):
        return
    id_model = resolve_model_path(rp, condition, app, "id",
                                  must_exist=not args.dry_run)
    _log(f"[RUN ] seg={seg}  tool=id  app={app}  "
         f"model={os.path.basename(id_model)}")
    id_xml = prepare_id_setup(cp=cp, rp=rp, seg=seg, app=app,
                              dry_run=args.dry_run)
    _log(f"[OK  ] seg={seg}  tool=id  app={app}  setup={id_xml}")
    if args.no_run_id or args.dry_run:
        _log(f"[DONE] seg={seg}  tool=id  app={app}  "
             f"(setup only; run skipped)")
        return
    id_sto = run_id(cp=cp, rp=rp, seg=seg, app=app, dry_run=False)
    _log(f"[DONE] seg={seg}  tool=id  app={app}  -> {id_sto}")


def _run_so(*, cp, rp, seg, app, args, condition):
    if _try_skip_existing(cp=cp, seg=seg, tool="so", app=app, args=args):
        return
    so_model = resolve_model_path(rp, condition, app, "so",
                                  must_exist=not args.dry_run, seg=seg)
    _log(f"[RUN ] seg={seg}  tool=so  app={app}  "
         f"model={os.path.basename(so_model)}")
    so_xml = prepare_so_setup(cp=cp, rp=rp, seg=seg, app=app,
                              dry_run=args.dry_run)
    _log(f"[OK  ] seg={seg}  tool=so  app={app}  setup={so_xml}")
    if args.no_run_so or args.dry_run:
        _log(f"[DONE] seg={seg}  tool=so  app={app}  "
             f"(setup only; run skipped)")
        return
    # RUN is dispatched to a fresh subprocess (see opensim_pipeline_handlers
    # module docstring) — required to avoid the OpenSim SET+RUN in-process
    # silent-skip bug that the OLD pipeline worked around by splitting
    # ``*_SET.py`` and ``*_RUN.py`` into separate files.
    run_so(cp=cp, rp=rp, seg=seg, app=app, dry_run=False,
           timeout_s=args.tool_timeout)
    _log(f"[DONE] seg={seg}  tool=so  app={app}  "
         f"-> {cp.so_dir(cp.seg_to_section(seg), app)}")


def _run_bk(*, cp, rp, seg, args):
    if _try_skip_existing(cp=cp, seg=seg, tool="bk", app=None, args=args):
        return
    _log(f"[RUN ] seg={seg}  tool=bk  "
         f"model={os.path.basename(rp.model_path(''))}")
    bk_xml = prepare_bk_setup(cp=cp, rp=rp, seg=seg,
                              bk_ik_app=args.bk_ik_app,
                              dry_run=args.dry_run)
    _log(f"[OK  ] seg={seg}  tool=bk  setup={bk_xml}")
    if args.no_run_bk or args.dry_run:
        _log(f"[DONE] seg={seg}  tool=bk  (setup only; run skipped)")
        return
    run_bk(cp=cp, rp=rp, seg=seg, dry_run=False,
           timeout_s=args.tool_timeout)
    _log(f"[DONE] seg={seg}  tool=bk  "
         f"-> {cp.bk_dir(cp.seg_to_section(seg))}")


def _run_jr(*, cp, rp, seg, app, args, condition):
    if _try_skip_existing(cp=cp, seg=seg, tool="jr", app=app, args=args):
        return
    jr_model = resolve_model_path(rp, condition, app, "jr",
                                  must_exist=not args.dry_run, seg=seg)
    _log(f"[RUN ] seg={seg}  tool=jr  app={app}  "
         f"model={os.path.basename(jr_model)}")
    jr_xmls = prepare_jr_setup(cp=cp, rp=rp, seg=seg, app=app,
                               dry_run=args.dry_run)
    for x in jr_xmls:
        _log(f"[OK  ] seg={seg}  tool=jr  app={app}  setup={x}")
    if args.no_run_jr or args.dry_run:
        _log(f"[DONE] seg={seg}  tool=jr  app={app}  "
             f"(setup only; run skipped)")
        return
    # RUN dispatched to a fresh subprocess (see opensim_pipeline_handlers).
    run_jr(cp=cp, rp=rp, seg=seg, app=app, dry_run=False,
           timeout_s=args.tool_timeout)
    _log(f"[DONE] seg={seg}  tool=jr  app={app}  "
         f"-> {cp.jr_dir(cp.seg_to_section(seg), app)}")


def _fail_result(
    seg: str,
    tool: str,
    app: str | None,
    exc: BaseException,
    *,
    condition: str,
) -> dict:
    freeze = getattr(exc, "freeze_sim_time", None)
    out = {
        "ok": False,
        "seg": seg,
        "condition": condition,
        "tool": tool,
        "app": app if app is not None else "(shared)",
        "error": f"{type(exc).__name__}: {exc}",
    }
    if freeze is not None:
        out["freeze_sim_time"] = float(freeze)
    return out


def _run_one_segment(
    namecode: str,
    condition: str,
    seg: str,
    tools: list[str],
    apps: list[str],
    run_flags: dict,
) -> dict:
    """Run all selected tools for one segment. Spawn-safe top-level worker.

    Returns ``{"ok": True, "seg": ..., "condition": ...}`` or a structured
    failure dict. Worker process should exit after this returns
    (``max_tasks_per_child=1``) so OpenSim native memory is reclaimed by
    the OS.
    """
    args = SimpleNamespace(**run_flags)
    try:
        rp = ResultPaths(namecode)
        cp = rp.for_condition(condition)

        # App loop only when a selected tool actually varies by app.
        # ID is not in this loop — it runs once for HeavyHand below.
        if any(t in tools for t in _APP_LOOP_TOOLS):
            for app in apps:
                if "extload" in tools:
                    try:
                        _run_extload(cp=cp, seg=seg, app=app, args=args)
                    except Exception as exc:
                        return _fail_result(
                            seg, "extload", app, exc, condition=condition,
                        )

                if "ik" in tools:
                    try:
                        _run_ik(cp=cp, rp=rp, seg=seg, app=app,
                                args=args, condition=condition)
                    except Exception as exc:
                        return _fail_result(
                            seg, "ik", app, exc, condition=condition,
                        )

                if "so" in tools:
                    try:
                        _run_so(cp=cp, rp=rp, seg=seg, app=app,
                                args=args, condition=condition)
                    except Exception as exc:
                        return _fail_result(
                            seg, "so", app, exc, condition=condition,
                        )

                if "jr" in tools:
                    try:
                        _run_jr(cp=cp, rp=rp, seg=seg, app=app,
                                args=args, condition=condition)
                    except Exception as exc:
                        return _fail_result(
                            seg, "jr", app, exc, condition=condition,
                        )

        if "id" in tools and ID_APP in apps:
            try:
                _run_id(cp=cp, rp=rp, seg=seg, app=ID_APP,
                        args=args, condition=condition)
            except Exception as exc:
                return _fail_result(
                    seg, "id", ID_APP, exc, condition=condition,
                )

        if "bk" in tools:
            try:
                _run_bk(cp=cp, rp=rp, seg=seg, args=args)
            except Exception as exc:
                return _fail_result(
                    seg, "bk", "(shared)", exc, condition=condition,
                )

        return {"ok": True, "seg": seg, "condition": condition}
    except Exception as exc:
        return _fail_result(seg, "setup", None, exc, condition=condition)


def _handle_segment_result(
    *,
    namecode: str,
    condition: str,
    result: dict,
    update_trouble_sheet: bool,
    dry_run: bool,
) -> bool:
    """Log result; record trouble if failed. Returns True if ok."""
    seg = result.get("seg", "?")
    if result.get("ok"):
        _log(f"[OK  ] condition={condition}  seg={seg}")
        return True

    tool = result.get("tool", "?")
    app = result.get("app", "(shared)")
    err = result.get("error", "")
    freeze = result.get("freeze_sim_time")
    freeze_txt = (
        f"  freeze_sim_time_s={float(freeze):.6g}"
        if freeze is not None
        else ""
    )
    _log(
        f"[FAIL] condition={condition}  seg={seg}  "
        f"tool={tool}  app={app}{freeze_txt}  {err}"
    )

    if dry_run or not update_trouble_sheet:
        return False

    try:
        entry = record_trouble(
            namecode=namecode,
            condition=condition,
            segment=seg,
            tool=str(tool),
            app=str(app),
            error=str(err),
            freeze_sim_time=(
                float(freeze) if freeze is not None else None
            ),
        )
        freeze_mark = (
            f"  freeze_sim_time_s={entry['freeze_sim_time']}"
            if "freeze_sim_time" in entry
            else ""
        )
        _log(
            f"[TROUBLE] recorded  section={entry['section']}  "
            f"tool={entry['tool']}  app={entry['app']}  "
            f"seg={entry['segment']}  mark=☒{freeze_mark}"
        )
    except Exception as exc:
        _log(f"[TROUBLE] failed to record: {type(exc).__name__}: {exc}")
    return False


def _collect_subject_work(
    *,
    namecode: str,
    conditions: list[str],
    tools: list[str],
    args,
    raw_apps: str | None,
    raw_segments: str | None,
) -> list[tuple[str, str, list[str]]]:
    """Prepare trees and return ``(condition, seg, apps)`` tasks for one subject.

    Workers share one pool across all conditions of this subject so a free
    worker can start the next condition's trial without waiting for the
    current condition to drain.
    """
    rp = ResultPaths(namecode)
    run_app_loop = any(t in tools for t in _APP_LOOP_TOOLS)
    run_bk = "bk" in tools
    work: list[tuple[str, str, list[str]]] = []

    _log("\n" + "=" * 60)
    _log("[OpenSim Pipeline]")
    _log(f"  namecode  : {namecode}")
    _log(f"  subject   : {rp.sub_label}")
    _log(f"  protocol  : {rp.protocol}")
    _log(f"  conditions: {conditions}")
    _log(f"  tools     : {tools}")
    _log(f"  dry_run   : {args.dry_run}")
    _log(f"  skip_existing : {args.skip_existing}")
    _log(f"  tool_timeout : {args.tool_timeout}  "
         f"(log-stall interval; None = disabled)")

    for condition in conditions:
        cp = rp.for_condition(condition)
        apps = _pick_apps(cp, raw_apps)
        segments = _pick_segments(cp, raw_segments)
        error_log = set(cp.error_log or [])
        cp.build_tree()

        _log(f"\n--- condition={condition} ---")
        _log(f"  apps      : {apps}")
        if "id" in tools:
            if ID_APP in apps:
                _log(f"  id        : {ID_APP} only (not looped over other apps)")
            else:
                _log(f"  id        : skipped ({ID_APP} not in selected apps)")
        _log(f"  segments  : {len(segments)} selected")
        if error_log:
            _log(f"  error_log : {sorted(error_log)}")

        runnable = [s for s in segments if s not in error_log]
        for seg in segments:
            if seg in error_log:
                _log(f"[SKIP] condition={condition}  seg={seg} (in error_log)")

        run_id = "id" in tools and ID_APP in apps
        if not runnable:
            _log(f"[OpenSim Pipeline] skip {namecode} / {condition}  (no segments)")
            continue
        if not (run_app_loop or run_id or run_bk):
            _log(
                f"[OpenSim Pipeline] skip {namecode} / {condition}  "
                f"(no selected tool applies to apps={apps})"
            )
            continue

        _print_structure_validation_sample(rp, cp, apps, runnable)
        for seg in runnable:
            work.append((condition, seg, apps))

    return work


def _run_segment_batch(
    *,
    phase_label: str,
    namecode: str,
    work: list[tuple[str, str, list[str]]],
    phase_tools: list[str],
    run_flags: dict,
    args,
) -> list[dict]:
    """Run ``phase_tools`` over ``work`` using a spawn-safe segment pool."""
    if not work or not phase_tools:
        return []
    workers = _resolve_workers(args.workers, len(work))
    n_task = len(work)
    _log(
        f"\n[OpenSim Pipeline] {phase_label}  tools={phase_tools}  "
        f"workers={workers}  tasks={n_task}"
    )

    failures: list[dict] = []
    if workers == 1:
        for i_task, (condition, seg, apps) in enumerate(work, start=1):
            _log(
                f"\n===== [{phase_label}] ({i_task}/{n_task}) "
                f"condition={condition}  seg={seg}  START ====="
            )
            result = _run_one_segment(
                namecode, condition, seg, phase_tools, apps, run_flags,
            )
            ok = _handle_segment_result(
                namecode=namecode,
                condition=condition,
                result=result,
                update_trouble_sheet=not args.no_trouble_sheet,
                dry_run=args.dry_run,
            )
            if ok:
                _log(
                    f"===== [{phase_label}] ({i_task}/{n_task}) "
                    f"condition={condition}  seg={seg}  COMPLETE ====="
                )
            else:
                failures.append(result)
                _log(
                    f"===== [{phase_label}] ({i_task}/{n_task}) "
                    f"condition={condition}  seg={seg}  FAILED ====="
                )
    else:
        ctx = get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=workers,
            mp_context=ctx,
            max_tasks_per_child=1,
        ) as pool:
            futures = {
                pool.submit(
                    _run_one_segment,
                    namecode, condition, seg, phase_tools, apps, run_flags,
                ): (condition, seg)
                for condition, seg, apps in work
            }
            done_n = 0
            for fut in as_completed(futures):
                condition, seg = futures[fut]
                done_n += 1
                try:
                    result = fut.result()
                except Exception as exc:
                    result = _fail_result(
                        seg, "worker", None, exc, condition=condition,
                    )
                ok = _handle_segment_result(
                    namecode=namecode,
                    condition=condition,
                    result=result,
                    update_trouble_sheet=not args.no_trouble_sheet,
                    dry_run=args.dry_run,
                )
                if ok:
                    _log(
                        f"===== [{phase_label}] ({done_n}/{n_task}) "
                        f"condition={condition}  seg={seg}  COMPLETE ====="
                    )
                else:
                    failures.append(result)
                    _log(
                        f"===== [{phase_label}] ({done_n}/{n_task}) "
                        f"condition={condition}  seg={seg}  FAILED ====="
                    )
    return failures


def _collect_all_subject_ik_work(namecode: str) -> list[tuple[str, str, list[str]]]:
    """All (condition, seg, ['MeasuredEHF']) tasks for a subject, excluding error_log."""
    rp = ResultPaths(namecode)
    out: list[tuple[str, str, list[str]]] = []
    for cond in rp.conditions:
        cp = rp.for_condition(cond)
        cp.build_tree()
        err_set = set(cp.error_log or [])
        for seg in cp.all_sections():
            if seg in err_set:
                continue
            out.append((cond, seg, ["MeasuredEHF"]))
    return out


def _ensure_chestfix_and_heavyhand(
    namecode: str,
    *,
    need_heavyhand: bool,
    args,
) -> None:
    """Phase 2: ensure ``SUB{n}_ChestFix.osim`` (via full-IK fitting) and HeavyHand osim."""
    rp = ResultPaths(namecode)
    chestfix_path = rp.chestfix_model_path()
    refitted = False

    if (not os.path.isfile(chestfix_path)) or args.refit_chest_wrap:
        fit_workers = (
            (os.cpu_count() or 1)
            if args.workers == 0
            else max(1, int(args.workers))
        )
        if args.dry_run:
            _log(
                f"\n[DRY ] Phase 2: chest_wrap_geometry_fitting({namecode}, "
                f"workers={fit_workers}) -> {chestfix_path}"
            )
            refitted = True
        else:
            _log(
                f"\n[OpenSim Pipeline] Phase 2: chest_wrap_geometry_fitting  "
                f"subject={rp.sub_label}  workers={fit_workers}"
            )
            fitting_dir = os.path.join(
                CODES_DIR, "b_Build_Model", "After_IK_chest_wrap_geometry_fitting",
            )
            if fitting_dir not in sys.path:
                sys.path.insert(0, fitting_dir)
            import _fitting_paths  # noqa: F401
            from chest_ellipsoid_opt_lib import fit_chest_wrap_for_subject

            payload = fit_chest_wrap_for_subject(
                namecode, workers=fit_workers,
            )
            _log(
                f"[DONE] Phase 2: chest_wrap_geometry_fitting -> "
                f"{payload['out_osim']}  (n_ik={payload.get('n_ik_jobs')})"
            )
            refitted = True
    else:
        _log(
            f"[SKIP] Phase 2: chest_wrap_geometry_fitting  "
            f"(exists: {os.path.basename(chestfix_path)})"
        )

    if not need_heavyhand:
        return

    from pipeline_rules import box_kg_from_cond

    weights = sorted({
        box_kg_from_cond(c) for c in subjects[namecode]["conditions"]
    })
    hh_paths = [rp.model_path(f"HeavyHand_{w}kg") for w in weights]
    chestfix_mtime = (
        os.path.getmtime(chestfix_path)
        if os.path.isfile(chestfix_path)
        else 0.0
    )
    stale_or_missing = refitted or any(
        (not os.path.isfile(p)) or (os.path.getmtime(p) < chestfix_mtime)
        for p in hh_paths
    )
    if stale_or_missing:
        if args.dry_run:
            _log(
                f"[DRY ] Phase 2: build_heavyhand_models({namecode}) from "
                f"{os.path.basename(chestfix_path)} -> "
                f"{[os.path.basename(p) for p in hh_paths]}"
            )
        else:
            b_model_dir = os.path.join(CODES_DIR, "b_Build_Model")
            if b_model_dir not in sys.path:
                sys.path.insert(0, b_model_dir)
            from add_hand_mass_model import build_heavyhand_models

            _log(
                f"[OpenSim Pipeline] Phase 2: building HeavyHand osim from "
                f"{os.path.basename(chestfix_path)}"
            )
            built = build_heavyhand_models(
                namecode, overwrite=True, add_actuators=True,
            )
            _log(
                f"[DONE] Phase 2: HeavyHand osim ready ({len(built)} file(s))"
            )
    else:
        _log(
            f"[SKIP] Phase 2: HeavyHand osim up-to-date "
            f"({len(hh_paths)} file(s))"
        )


def _run_early_window_retries(
    namecode: str,
    so_failures: list[dict],
    *,
    args,
) -> set[tuple[str, str, str]]:
    """Phase 5: retry SO initial muscle-fiber equilibrium failures from 0.05 s + pad.

    Returns ``{(condition, seg, app), ...}`` keys that succeeded.
    """
    retry_dir = os.path.join(THIS_DIR, "troubleshoot_so", "rerun_freeze")
    if retry_dir not in sys.path:
        sys.path.insert(0, retry_dir)
    from RETRY_so_early_window import (
        EDGE_START_S,
        _retry_worker,
        is_freeze_stall_trouble,
        is_interrupt_error,
    )

    candidates: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for fr in so_failures:
        if str(fr.get("tool", "")).lower() != "so":
            continue
        err = str(fr.get("error") or "")
        if is_interrupt_error(err) or is_freeze_stall_trouble(fr):
            continue
        cond = str(fr.get("condition") or "")
        seg = str(fr.get("seg") or "")
        app = str(fr.get("app") or "")
        if not cond or not seg or not app or app == "(shared)":
            continue
        key = (cond, seg, app)
        if key in seen:
            continue
        seen.add(key)
        candidates.append({
            "namecode": namecode,
            "condition": cond,
            "segment": seg,
            "app": app,
            "start_time": EDGE_START_S,
            "dry_run": False,
        })

    if not candidates:
        return set()

    n = len(candidates)
    workers = _resolve_workers(args.workers, n)
    _log(
        f"\n[OpenSim Pipeline] Phase 5: early-window equilibrium retry "
        f"(t0={EDGE_START_S} s + 0.01–0.04 s pad)  cases={n}  workers={workers}"
    )

    resolved: set[tuple[str, str, str]] = set()
    if workers == 1:
        for i, payload in enumerate(candidates, start=1):
            tag = f"{payload['condition']} {payload['segment']} {payload['app']}"
            _log(f"  [EARLY-RETRY {i}/{n}] {tag}")
            res = _retry_worker(payload)
            if res.get("ok"):
                _log(f"  [EARLY-RETRY OK  ] {tag}")
                resolved.add((
                    payload["condition"], payload["segment"], payload["app"],
                ))
            else:
                _log(f"  [EARLY-RETRY FAIL] {tag}  {res.get('error')}")
    else:
        ctx = get_context("spawn")
        with ProcessPoolExecutor(
            max_workers=workers, mp_context=ctx, max_tasks_per_child=1,
        ) as pool:
            futs = {pool.submit(_retry_worker, p): p for p in candidates}
            done_n = 0
            for fut in as_completed(futs):
                payload = futs[fut]
                done_n += 1
                tag = f"{payload['condition']} {payload['segment']} {payload['app']}"
                try:
                    res = fut.result()
                except Exception as exc:
                    res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                if res.get("ok"):
                    _log(f"  [EARLY-RETRY OK  ] ({done_n}/{n}) {tag}")
                    resolved.add((
                        payload["condition"], payload["segment"], payload["app"],
                    ))
                else:
                    _log(f"  [EARLY-RETRY FAIL] ({done_n}/{n}) {tag}  {res.get('error')}")

    return resolved


def _run_one_subject(
    *,
    namecode: str,
    conditions: list[str],
    tools: list[str],
    args,
    raw_apps: str | None,
    raw_segments: str | None,
) -> list[dict]:
    """Run all conditions for one subject in phased order:

    Phase 1: ExtLoad + IK + BK (with full-subject IK barrier if ChestFix needs fitting)
    Phase 2: ``chest_wrap_geometry_fitting`` (→ ``SUB{n}_ChestFix.osim``) + HeavyHand osim
    Phase 3: ID (HeavyHand only, immediately after HeavyHand osim so BK+ID are ready for RiCTO)
    Phase 4: SO + JR (using ChestFix-based models)
    Phase 5: Early-window equilibrium auto-retry for SO failures (0.05 s + padding)
    """
    run_flags = _run_flags_from_args(args)
    work = _collect_subject_work(
        namecode=namecode,
        conditions=conditions,
        tools=tools,
        args=args,
        raw_apps=raw_apps,
        raw_segments=raw_segments,
    )
    if not work:
        _log(f"[OpenSim Pipeline] DONE  {namecode}  (no runnable segments)")
        return []

    rp = ResultPaths(namecode)
    phase1_tools = [t for t in tools if t in _PHASE1_TOOLS]
    has_dynamics = any(t in tools for t in _DYNAMICS_TOOLS)
    has_id = "id" in tools
    phase4_tools = [t for t in tools if t in _PHASE4_TOOLS]
    need_chestfix_fit = has_dynamics and (
        (not os.path.isfile(rp.chestfix_model_path())) or args.refit_chest_wrap
    )

    failures: list[dict] = []

    # ── Phase 1: ExtLoad + IK + BK ───────────────────────────────
    if need_chestfix_fit:
        # Full-subject IK barrier: chest_wrap_geometry_fitting must see ALL
        # valid IK trials of this subject (all conditions, excluding error_log).
        all_ik_work = _collect_all_subject_ik_work(namecode)
        ik_flags = dict(run_flags)
        if "ik" not in phase1_tools:
            ik_flags["skip_existing"] = True
        _log(
            f"[OpenSim Pipeline] Phase 1 (Full-Subject IK Barrier for "
            f"chest_wrap_geometry_fitting): {len(all_ik_work)} trial(s)"
        )
        failures.extend(
            _run_segment_batch(
                phase_label="Phase1-IK-All",
                namecode=namecode,
                work=all_ik_work,
                phase_tools=["ik"],
                run_flags=ik_flags,
                args=args,
            )
        )
        remaining_p1 = [t for t in phase1_tools if t != "ik"]
        if remaining_p1:
            failures.extend(
                _run_segment_batch(
                    phase_label="Phase1-ExtLoad-BK",
                    namecode=namecode,
                    work=work,
                    phase_tools=remaining_p1,
                    run_flags=run_flags,
                    args=args,
                )
            )
    elif phase1_tools:
        failures.extend(
            _run_segment_batch(
                phase_label="Phase1-ExtLoad-IK-BK",
                namecode=namecode,
                work=work,
                phase_tools=phase1_tools,
                run_flags=run_flags,
                args=args,
            )
        )

    # ── Phase 2: chest_wrap_geometry_fitting + HeavyHand osim ────
    if has_dynamics:
        need_hh = has_id or any(ID_APP in apps for _, _, apps in work)
        _ensure_chestfix_and_heavyhand(
            namecode, need_heavyhand=need_hh, args=args,
        )

    # ── Phase 3: ID (HeavyHand only; right after HeavyHand osim) ─
    if has_id:
        id_work = [(c, s, apps) for c, s, apps in work if ID_APP in apps]
        failures.extend(
            _run_segment_batch(
                phase_label="Phase3-ID",
                namecode=namecode,
                work=id_work,
                phase_tools=["id"],
                run_flags=run_flags,
                args=args,
            )
        )

    # ── Phase 4: SO + JR ─────────────────────────────────────────
    so_jr_failures: list[dict] = []
    if phase4_tools:
        so_jr_failures = _run_segment_batch(
            phase_label="Phase4-SO-JR",
            namecode=namecode,
            work=work,
            phase_tools=phase4_tools,
            run_flags=run_flags,
            args=args,
        )

    # ── Phase 5: Early-window equilibrium auto-retry ─────────────
    if (
        so_jr_failures
        and ("so" in phase4_tools)
        and (not args.dry_run)
        and (not args.no_run_so)
        and (not args.no_early_retry)
    ):
        resolved_keys = _run_early_window_retries(
            namecode, so_jr_failures, args=args,
        )
        if resolved_keys:
            so_jr_failures = [
                fr for fr in so_jr_failures
                if (
                    str(fr.get("condition") or ""),
                    str(fr.get("seg") or ""),
                    str(fr.get("app") or ""),
                ) not in resolved_keys
            ]
    failures.extend(so_jr_failures)

    if (not args.dry_run) and (not args.no_trouble_sheet):
        try:
            _, removed = prune_resolved_troubles()
            if removed:
                _log(
                    f"[TROUBLE] pruned {len(removed)} resolved "
                    f"(result files present again)"
                )
            if failures or removed:
                sub_n = sub_number_for_namecode(namecode)
                out = refresh_progress_sheet([sub_n])
                _log(f"[TROUBLE] Detail sheet refreshed → {out}")
        except Exception as exc:
            _log(
                f"[TROUBLE] sheet refresh failed: "
                f"{type(exc).__name__}: {exc}"
            )

    _log(
        f"[OpenSim Pipeline] DONE  {namecode}  "
        f"conditions={len(conditions)}  tasks={len(work)}  "
        f"failures={len(failures)}"
    )
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "OpenSim pipeline (ExtLoad / IK / ID / SO / BK / JR). "
            "SO cases that only run from 0.05 s are a separate "
            "retry: RETRY_so_early_window.py"
        ),
        epilog=__doc__,
    )
    parser.add_argument(
        "--namecode", default=None,
        help="Comma-separated SUB_Info namecode(s). "
             "Omit to run all subjects.",
    )
    parser.add_argument(
        "--condition", default=None,
        help="Comma-separated condition key(s) per selected subject. "
             "Omit to run all conditions of each subject.",
    )
    parser.add_argument(
        "--tools", default="extload,ik",
        help=f"Comma-separated subset of {list(VALID_TOOLS)} "
             "(execution order is fixed regardless of input order). "
             f"id runs only for {ID_APP}, once per segment.",
    )
    parser.add_argument(
        "--apps", default=None,
        help="Comma-separated app names; default is all protocol apps",
    )
    parser.add_argument(
        "--segments", default=None,
        help="Comma-separated segment labels (e.g., 1AB,1BC,1CA); "
             "default is all segments",
    )
    # Backward-compat alias in case old cells still use --sections.
    parser.add_argument("--sections", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true",
                        help="No file execution; only print planned actions")
    parser.add_argument(
        "--skip-existing", action="store_true",
        help="Skip a tool step when its pipeline output already exists "
             "(ExtLoad: SETUP_*.xml; IK: .mot; ID InverseDynamics / "
             "SO force / BK pos_global / JR ReactionLoads .sto). "
             "Missing outputs are still run.",
    )
    parser.add_argument(
        "--workers", type=int, default=1,
        help="Parallel segment workers (default: 1 = sequential). "
             "Use 0 for os.cpu_count(). One shared pool per subject "
             "covers all of that subject's conditions so idle workers "
             "pick up the next condition's trials. Each worker exits "
             "after one segment to reclaim OpenSim memory. Keep modest "
             "if RAM-limited.",
    )
    parser.add_argument(
        "--no-trouble-sheet", action="store_true",
        help="Do not write pipeline_trouble.json / Detail ☒ on failures",
    )
    parser.add_argument(
        "--extload-template",
        default=r"E:\Dropbox\SEL\BOX\OpenSim\_Main_\SETUP_ExtLoad.xml",
        help="Template XML path for ExtLoad setup generation",
    )
    parser.add_argument(
        "--ik-template-default",
        default=r"E:\Dropbox\SEL\BOX\OpenSim\_Main_\SETUP_IK_APP1,2.xml",
        help="Default IK template path",
    )
    parser.add_argument(
        "--ik-template-addbox",
        default=r"E:\Dropbox\SEL\BOX\OpenSim\_Main_\SETUP_IK_APP3,4.xml",
        help="IK template path for AddBox-like model",
    )
    parser.add_argument(
        "--bk-ik-app", default="MeasuredEHF",
        help="Which app's IK / ExtLoad to bind into the (segment-level) BK setup "
             "(default: MeasuredEHF — kinematics-only, mass-independent)",
    )
    parser.add_argument(
        "--tool-timeout", type=float, default=DEFAULT_ANALYZE_TIMEOUT_S,
        help="Log-stall interval (seconds) for each SO/BK/JR AnalyzeTool "
             f"subprocess (default: {DEFAULT_ANALYZE_TIMEOUT_S:.0f} = 5 min). "
             "Every this many seconds the worker opensim.log is checked; "
             "if size/mtime are unchanged the job is killed as frozen and "
             "freeze_sim_time is recorded in pipeline_trouble.json / "
             "pipeline_freeze_sim_times.json. Use 0 to disable.",
    )
    parser.add_argument("--no-run-id", action="store_true",
                        help="Only write ID setup XMLs, do not execute the tool")
    parser.add_argument("--no-run-so", action="store_true",
                        help="Only write SO setup XMLs, do not execute the tool")
    parser.add_argument("--no-run-bk", action="store_true",
                        help="Only write BK setup XMLs, do not execute the tool")
    parser.add_argument("--no-run-jr", action="store_true",
                        help="Only write JR setup XMLs, do not execute the tool")
    parser.add_argument(
        "--refit-chest-wrap", action="store_true",
        help="Force re-running chest_wrap_geometry_fitting (and HeavyHand osim "
             "rebuild) across all subject IK trials even if SUB{n}_ChestFix.osim exists.",
    )
    parser.add_argument(
        "--no-early-retry", action="store_true",
        help="Disable automatic Phase 5 early-window (0.05 s + padding) retry "
             "for SO initial muscle-fiber equilibrium failures.",
    )
    args = parser.parse_args()

    if args.workers < 0:
        raise ValueError("--workers must be >= 0")
    if args.tool_timeout < 0:
        raise ValueError("--tool-timeout must be >= 0 (0 disables)")
    if args.tool_timeout == 0:
        args.tool_timeout = None

    namecodes = _pick_namecodes(args.namecode)
    tools = _parse_tools(args.tools)
    raw_segments = (
        args.segments if args.segments is not None else args.sections
    )

    # One job per subject: worker pool spans all selected conditions.
    jobs: list[tuple[str, list[str]]] = []
    for namecode in namecodes:
        jobs.append((namecode, _pick_conditions(namecode, args.condition)))

    _log("[OpenSim Pipeline] JOB PLAN")
    _log(f"  namecodes : {namecodes}")
    _log(f"  jobs      : {len(jobs)}  (one shared pool per subject)")
    _log(f"  tools     : {tools}")
    _log(f"  apps arg  : {args.apps!r}  (None → all protocol apps per condition)")
    _log(f"  segments  : {raw_segments!r}  (None → all segments per condition)")
    _log(f"  workers   : {args.workers}  (0 → cpu_count; clamped per subject)")
    _log(f"  dry_run   : {args.dry_run}")
    _log(f"  skip_existing : {args.skip_existing}")
    for i, (nc, conds) in enumerate(jobs, start=1):
        _log(f"    ({i}/{len(jobs)}) {nc} / conditions={conds}")

    all_failures: list[tuple[str, str, dict]] = []
    for i, (namecode, conditions) in enumerate(jobs, start=1):
        _log(
            f"\n######## SUBJECT ({i}/{len(jobs)}) {namecode}  "
            f"conditions={conditions} ########"
        )
        fails = _run_one_subject(
            namecode=namecode,
            conditions=conditions,
            tools=tools,
            args=args,
            raw_apps=args.apps,
            raw_segments=raw_segments,
        )
        for fr in fails:
            all_failures.append(
                (namecode, str(fr.get("condition", "?")), fr)
            )

    if all_failures:
        _log("\n[OpenSim Pipeline] FAILURE SUMMARY")
        for namecode, condition, fr in all_failures:
            _log(
                f"  {namecode} / {condition} / seg={fr.get('seg')}  "
                f"tool={fr.get('tool')}  app={fr.get('app')}  "
                f"{fr.get('error')}"
            )
        _log(
            f"[OpenSim Pipeline] COMPLETED WITH FAILURES  "
            f"n={len(all_failures)}"
        )
        sys.exit(1)

    _log("\n[OpenSim Pipeline] ALL REQUESTED WORK COMPLETE")


if __name__ == "__main__":
    main()
