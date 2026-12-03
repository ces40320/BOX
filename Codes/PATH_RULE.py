import os
import shutil
import glob

import SUB_Info as _sub_info
import config_methods as _cfg

# ═══════════════════════════════════════════════════════════════
#  모듈 수준 — 피험자에 의존하지 않는 상수·경로·유틸
# ═══════════════════════════════════════════════════════════════

prototype = None                                # None → "_Main_", 문자열 → 프로토타입. # TODO: 추후 config 파일로 이주 필요
COWORK_ROOT_DIR = r"E:\Dropbox\SEL\BOX"         # TODO: 추후 config 파일로 이주 필요

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CODE_DIR)
DATA_DIR = os.path.join(COWORK_ROOT_DIR, "Experiment")
# RiCTO / 논문용 분석 산출물 (OpenSim ExtLoad.mot 와 분리)
ANALYSIS_DIR = os.path.join(ROOT_DIR, "Analysis")
os.makedirs(ANALYSIS_DIR, exist_ok=True)

if prototype is not None:
    OPENSIM_DIR        = os.path.join(ROOT_DIR,         "OpenSim_Process", str(prototype))
    COWORK_OPENSIM_DIR = os.path.join(COWORK_ROOT_DIR,  "OpenSim_Process", str(prototype))
else:
    OPENSIM_DIR        = os.path.join(ROOT_DIR,         "OpenSim_Process", "_Main_")
    COWORK_OPENSIM_DIR = os.path.join(COWORK_ROOT_DIR,  "OpenSim_Process", "_Main_")
os.makedirs(OPENSIM_DIR, exist_ok=True)

DATA_SUB_NAMECODE_li = list(_sub_info.subjects.keys())

# ── Static calibration (Scale 마커) ──────────────────────────────
# 실험 데이터: ``…/<namecode>/Labeled/`` 안에서 다음 파일명 중 하나를 사용.
# 산출: ``…/<protocol>/<SUBn>/Model_osim/static.trc`` (OpenSim `Units=m` TRC)
STATIC_C3D_FILENAMES: tuple[str, ...] = ("Static.c3d", "static.c3d")
STATIC_TRC_FILENAME: str = "static.trc"

C3D_PATH_li = [
    glob.glob(os.path.join(DATA_DIR, namecode, "Labeled", "*.c3d"))
    for namecode in DATA_SUB_NAMECODE_li
]
RigidBody_PATH_li = [
    glob.glob(os.path.join(DATA_DIR, namecode, "RigidBody", "*.csv"))
    for namecode in DATA_SUB_NAMECODE_li
]


def mirror_to_cowork(src_path):
    """OPENSIM_DIR 내 파일/폴더를 COWORK_OPENSIM_DIR에 복사."""
    if not COWORK_OPENSIM_DIR:
        return
    rel = os.path.relpath(src_path, OPENSIM_DIR)
    dst = os.path.join(COWORK_OPENSIM_DIR, rel)
    if os.path.isdir(src_path):
        shutil.copytree(src_path, dst, dirs_exist_ok=True)
    else:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src_path, dst)
    print(f"  [CoWork] Mirrored: {dst}")


def _ensure_dir(*parts) -> str:
    d = os.path.join(*parts)
    os.makedirs(d, exist_ok=True)
    return d


# ── SO 트러블슈팅 / 진단 산출물 배치 ─────────────────────────────
# 같은 접근법 이름을 코드(c_Run_Tools/troubleshoot_so/<approach>),
# SO 결과 하위폴더(SO_<app>/troubleshoot_so/<approach>),
# 진단 폴더(Analysis/<protocol>/_diagnosis/<approach>)에 공통 사용.
TROUBLESHOOT_SO_DIRNAME = "troubleshoot_so"
TROUBLESHOOT_SO_APPROACHES: tuple[str, ...] = (
    "rerun_freeze",   # 멈춘 시점 이후 재실행 (0.05 s 시작 재시도, 멈춤 구간 건너뛰기)
    "wrap_gapfill",   # IK 기반 길이 튐 구간 탐지 → 구간별 SO + 이어붙이기
    "wrap_fbp",       # 근육 경로를 관절각 함수로 바꾼 트라이얼 전용 osim
)
# _diagnosis 하위 전용 폴더 (SO 결과 하위폴더에는 없음)
# quality_check / wrap_* / rerun_freeze Analysis archives are historical only —
# keep pipeline_state (+ chest_wrap written by wrap geometry tools).
DIAGNOSIS_SUBDIRS: tuple[str, ...] = (
    "pipeline_state",  # 코드가 읽고 쓰는 파이프라인 상태 파일 (progress / trouble / freeze times)
    "pipeline_runs",   # 배치 실행 / 게이트 감시 로그
)


def diagnosis_dir(protocol: str, *parts: str) -> str:
    """``Analysis/<protocol>/_diagnosis/<parts…>`` (생성 포함)."""
    return _ensure_dir(ANALYSIS_DIR, protocol, "_diagnosis", *parts)


def pipeline_state_path(protocol: str, filename: str) -> str:
    """파이프라인 상태 파일 경로 (``pipeline_progress.xlsx`` 등)."""
    return os.path.join(diagnosis_dir(protocol, "pipeline_state"), filename)


# ═══════════════════════════════════════════════════════════════
#  ResultPaths — 피험자 단위 경로·파일명 빌더
# ═══════════════════════════════════════════════════════════════

class ResultPaths:
    """피험자(namecode) 1명에 대한 입출력 경로 및 파일명 빌더.

    ``__init__`` 에서 메타데이터를 한 번 조회하므로
    이후 호출에서 namecode 반복 불필요.

    >>> rp = ResultPaths("260306_KTH")
    >>> rp.trc_name("7kg_10bpm", "1AB")
    'SUB2_7kg_10bpm_1AB.trc'
    >>> cp = rp.for_condition("7kg_10bpm")
    >>> cp.trc_path("1AB")
    '…/Asymmetric/SUB2/7kg_10bpm/AB/Markers/SUB2_7kg_10bpm_1AB.trc'
    """

    def __init__(self, namecode: str):
        info = _sub_info.subjects[namecode]
        pcfg = _cfg.PROTOCOL_Candidates[info["protocol"]]

        self.namecode     = namecode
        self.sub_label    = f"SUB{info['SUB_number']}"
        self.protocol     = info["protocol"]
        self.conditions   = info["conditions"]
        self.style        = pcfg["segment_style"]
        self.apps         = pcfg["APPs"]
        self.segmentation = pcfg["segmentation"]

        self.c3d_dir   = os.path.join(DATA_DIR, namecode, "Labeled")
        self.rigid_dir = os.path.join(DATA_DIR, namecode, "RigidBody")
        self.sub_dir   = _ensure_dir(OPENSIM_DIR, self.protocol, self.sub_label)
        self.model_dir = _ensure_dir(self.sub_dir, "Model_osim")

    # ── 디렉토리 ─────────────────────────────────────────────

    def condition_dir(self, cond: str) -> str:
        return _ensure_dir(self.sub_dir, cond)

    def section_dir(self, cond: str, section: str) -> str:
        return _ensure_dir(self.sub_dir, cond, section)

    def result_dir(self, cond: str, section: str, folder: str) -> str:
        return _ensure_dir(self.sub_dir, cond, section, folder)

    def markers_dir(self, cond: str, section: str) -> str:
        return self.result_dir(cond, section, "Markers")

    def extload_dir(self, cond: str, section: str) -> str:
        return self.result_dir(cond, section, "ExtLoad")

    def ik_dir(self, cond: str, section: str, suffix: str = "") -> str:
        """e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB/IK`` (suffix 없음)
           e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB/IK_AddBox``"""
        return self.result_dir(cond, section, f"IK_{suffix}" if suffix else "IK")

    def bk_dir(self, cond: str, section: str) -> str:
        return self.result_dir(cond, section, "BK")

    def id_dir(self, cond: str, section: str, app: str) -> str:
        """e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB/ID_MeasuredEHF``"""
        return self.result_dir(cond, section, f"ID_{app}")

    def so_dir(self, cond: str, section: str, app: str) -> str:
        return self.result_dir(cond, section, f"SO_{app}")

    def jr_dir(self, cond: str, section: str, app: str) -> str:
        return self.result_dir(cond, section, f"JR_{app}")

    def so_troubleshoot_dir(self, cond: str, section: str, app: str,
                            approach: str, *, create: bool = True) -> str:
        """SO 트러블슈팅 부산물 폴더 (트라이얼 전용 osim, 미완성 sto 조각, 복구 기록).

        e.g. ``…/SUB8/15kg_16bpm/CA/SO_MeasuredEHF/troubleshoot_so/wrap_fbp``
        """
        if approach not in TROUBLESHOOT_SO_APPROACHES:
            raise ValueError(
                f"Unknown troubleshoot approach {approach!r}. "
                f"Valid: {TROUBLESHOOT_SO_APPROACHES}"
            )
        d = os.path.join(self.sub_dir, cond, section, f"SO_{app}",
                         TROUBLESHOOT_SO_DIRNAME, approach)
        if create:
            os.makedirs(d, exist_ok=True)
        return d

    # ── 파일명 생성 ──────────────────────────────────────────

    def model_name(self, model_type: str = "") -> str:
        """e.g. ``'SUB2_Scaled.osim'``, ``'SUB2_Scaled_HeavyHand.osim'``"""
        sfx = f"_{model_type}" if model_type else ""
        return f"{self.sub_label}_Scaled{sfx}.osim"

    def model_path(self, model_type: str = "") -> str:
        """e.g. ``…/Model_osim/SUB2_Scaled_HeavyHand.osim``"""
        return os.path.join(self.model_dir, self.model_name(model_type))

    def chestfix_model_name(self, tag: str = "") -> str:
        """Chest-wrap geometry-fitted model name (e.g. ``'SUB2_ChestFix.osim'``)."""
        return f"{self.sub_label}_ChestFix{tag}.osim"

    def chestfix_model_path(self, tag: str = "") -> str:
        """e.g. ``…/Model_osim/SUB2_ChestFix.osim``"""
        return os.path.join(self.model_dir, self.chestfix_model_name(tag))

    def static_trc_path(self) -> str:
        """Scale용 정적 트라이얼 마커 TRC (예: ``…/Model_osim/static.trc``).

        입력 C3D는 ``Labeled`` 디렉터리의 ``STATIC_C3D_FILENAMES`` 중 하나.
        형식은 ``lifting_io.write_trc`` 기준 (``Units=m``).
        """
        return os.path.join(self.model_dir, STATIC_TRC_FILENAME)

    def trc_name(self, cond: str, seg: str) -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB.trc'``"""
        return f"{self.sub_label}_{cond}_{seg}.trc"

    def extload_name(self, cond: str, seg: str, app: str) -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_ExtLoad_MeasuredEHF.mot'``"""
        return f"{self.sub_label}_{cond}_{seg}_ExtLoad_{app}.mot"

    def setup_extload_name(self, cond: str, seg: str, app: str) -> str:
        """e.g. ``'SETUP_ExtLoad_7kg_10bpm_1AB_MeasuredEHF.xml'``"""
        return f"SETUP_ExtLoad_{cond}_{seg}_{app}.xml"

    def ik_name(self, cond: str, seg: str, suffix: str = "") -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_IK.mot'``"""
        sfx = f"_{suffix}" if suffix else ""
        return f"{self.sub_label}_{cond}_{seg}{sfx}_IK.mot"

    def setup_ik_name(self, cond: str, seg: str, suffix: str = "") -> str:
        """e.g. ``'SETUP_IK_7kg_10bpm_1AB.xml'``"""
        sfx = f"_{suffix}" if suffix else ""
        return f"SETUP_IK_{cond}_{seg}{sfx}.xml"

    def bk_name(self, cond: str, seg: str, bk_type: str) -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_BodyKinematics_pos_global.sto'``"""
        return f"{self.sub_label}_{cond}_{seg}_BodyKinematics_{bk_type}.sto"

    def setup_bk_name(self, cond: str, seg: str) -> str:
        """e.g. ``'SETUP_BK_7kg_10bpm_1AB.xml'``"""
        return f"SETUP_BK_{cond}_{seg}.xml"

    def id_name(self, cond: str, seg: str, app: str) -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_MeasuredEHF_InverseDynamics.sto'``"""
        return f"{self.sub_label}_{cond}_{seg}_{app}_InverseDynamics.sto"

    def setup_id_name(self, cond: str, seg: str, app: str) -> str:
        """e.g. ``'SETUP_ID_7kg_10bpm_1AB_MeasuredEHF.xml'``"""
        return f"SETUP_ID_{cond}_{seg}_{app}.xml"

    def so_name(self, cond: str, seg: str, app: str, so_type: str) -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_HeavyHand_StaticOptimization_force.sto'``"""
        ext = "xml" if so_type == "control" else "sto"
        return (f"{self.sub_label}_{cond}_{seg}"
                f"_{app}_StaticOptimization_{so_type}.{ext}")

    def setup_so_name(self, cond: str, seg: str, app: str) -> str:
        """e.g. ``'SETUP_SO_7kg_10bpm_1AB_HeavyHand.xml'``"""
        return f"SETUP_SO_{cond}_{seg}_{app}.xml"

    def jr_name(self, cond: str, seg: str, app: str, suffix: str = "") -> str:
        """e.g. ``'SUB2_7kg_10bpm_1AB_PreRiCTO_JointReaction_ReactionLoads.sto'``"""
        sfx = f"_{suffix}" if suffix else ""
        return (f"{self.sub_label}_{cond}_{seg}"
                f"_{app}_JointReaction_ReactionLoads{sfx}.sto")

    def setup_jr_name(self, cond: str, seg: str, app: str,
                      suffix: str = "") -> str:
        """e.g. ``'SETUP_JR_7kg_10bpm_1AB_PreRiCTO.xml'``"""
        sfx = f"_{suffix}" if suffix else ""
        return f"SETUP_JR_{cond}_{seg}_{app}{sfx}.xml"

    # ── 유틸리티 ──────────────────────────────────────────────

    def seg_to_section(self, seg_label: str) -> str:
        """Map segment label to section name.

        Uses current ``1AB``-style labels.
        """
        for dir_name, prefix in _cfg.section_info(self.style):
            # style: 1AB, 2BC, ...
            if seg_label.endswith(prefix) and seg_label[:-len(prefix)].isdigit():
                return dir_name
        raise ValueError(f"Cannot map {seg_label!r} for style {self.style!r}")

    def resolve(self, cond: str, seg: str, folder: str,
                filename: str) -> str:
        """seg → section 자동 변환 후 절대경로 반환."""
        return os.path.join(
            self.result_dir(cond, self.seg_to_section(seg), folder), filename)

    def build_condition_tree(self, cond: str) -> None:
        """condition 하위 전체 section × analysis 디렉토리 일괄 생성."""
        for section, _ in _cfg.section_info(self.style):
            self.markers_dir(cond, section)
            self.extload_dir(cond, section)
            self.ik_dir(cond, section)
            self.bk_dir(cond, section)
            # ID is HeavyHand-only (pipeline_rules.ID_APP). Do not mkdir ID_<other>/.
            if "HeavyHand" in self.apps:
                self.id_dir(cond, section, "HeavyHand")
            for app in self.apps:
                self.so_dir(cond, section, app)
                self.jr_dir(cond, section, app)

    # ── 리스트 생성 ──────────────────────────────────────────

    def list_trc_names(self) -> list[str]:
        out = []
        for c, cv in self.conditions.items():
            for s in _cfg.section_labels(cv["cycles"], self.style):
                out.append(self.trc_name(c, s))
        return out

    def list_extload_names(self) -> list[str]:
        out = []
        for c, cv in self.conditions.items():
            for s in _cfg.section_labels(cv["cycles"], self.style):
                for a in self.apps:
                    out.append(self.extload_name(c, s, a))
        return out

    # ── ConditionPaths 팩토리 ─────────────────────────────────

    def for_condition(self, cond: str) -> "ConditionPaths":
        """condition 바인딩 하위 context 생성."""
        if cond not in self.conditions:
            raise KeyError(f"{cond!r} not in conditions of {self.namecode!r}")
        return ConditionPaths(self, cond)

    # ── Analysis (RiCTO 등) ──────────────────────────────────

    def ricto_root(self) -> str:
        """``Analysis/<protocol>/RiCTO`` (예: Analysis/Asymmetric/RiCTO)."""
        return _ensure_dir(ANALYSIS_DIR, self.protocol, "RiCTO")

    def ricto_summary_dir(self) -> str:
        """Flat Summary workbook dir (no SUB/cond subfolders)."""
        return _ensure_dir(self.ricto_root(), "Summary")

    def ricto_timeseries_dir(self, cond: str) -> str:
        """``…/TimeSeries/SUB{n}/{cond}/``."""
        return _ensure_dir(self.ricto_root(), "TimeSeries", self.sub_label, cond)

    def ricto_validation_dir(self) -> str:
        return _ensure_dir(self.ricto_root(), "_validation")

    def ricto_report_path(self) -> str:
        return os.path.join(
            self.ricto_summary_dir(), f"{self.sub_label}_RiCTO_report.xlsx"
        )

    def analysis_dir(self, *parts: str) -> str:
        """Deprecated layout helper → prefer ``ricto_*`` paths.

        Kept for callers that pass ``cond`` as first part via ConditionPaths.
        New layout: ``Analysis/<protocol>/RiCTO/...``.
        """
        base = [self.ricto_root()]
        base.extend(parts)
        return _ensure_dir(*base)


# ═══════════════════════════════════════════════════════════════
#  ConditionPaths — condition 바인딩 하위 context
# ═══════════════════════════════════════════════════════════════
#
#  ResultPaths 에 위임(delegation) 하되, condition 파라미터를 고정.
#  seg_label 만 넘기면 section 자동 추출 → 디렉토리 + 파일명 결합.
#
#  상속(IS-A) 대신 위임(HAS-A)을 택한 이유:
#    ConditionPaths 는 ResultPaths 의 "특수화"가 아니라
#    ResultPaths 의 "스코프 축소"이므로 composition 이 적합.
# ═══════════════════════════════════════════════════════════════

class ConditionPaths:
    """condition 1개에 바인딩된 경로 context.

    >>> cp = ResultPaths("260306_KTH").for_condition("7kg_10bpm")
    >>> cp.trc_path("1AB")
    '…/Asymmetric/SUB2/7kg_10bpm/AB/Markers/SUB2_7kg_10bpm_1AB.trc'
    >>> for section, segs in cp.section_segments().items():
    ...     for seg in segs:
    ...         print(cp.extload_path(seg, "HeavyHand"))
    """

    def __init__(self, parent: ResultPaths, cond: str):
        self._p        = parent
        self.cond      = cond
        self.cond_dir  = parent.condition_dir(cond)

        cv = parent.conditions[cond]
        self.n_cycles  = cv["cycles"]
        self.order     = cv["order"]
        self.error_log = cv.get("error_log", [])

    @property
    def sub_label(self) -> str: return self._p.sub_label
    @property
    def apps(self) -> list[str]: return self._p.apps

    # ── 섹션 / 세그먼트 조회 ──────────────────────────────────

    def section_segments(self) -> dict[str, list[str]]:
        """``{"AB": ["1AB","2AB",…], "BC": ["1BC",…], "CA": ["1CA",…]}``"""
        return _cfg.section_segment_labels(self.n_cycles, self._p.style)

    def all_sections(self) -> list[str]:
        """``["1AB","1BC","1CA","2AB","2BC","2CA",…]``"""
        return _cfg.section_labels(self.n_cycles, self._p.style)

    def seg_to_section(self, seg: str) -> str:
        return self._p.seg_to_section(seg)

    # ── 디렉토리 (condition 생략) ─────────────────────────────

    def section_dir(self, section: str) -> str:
        """e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB``"""
        return self._p.section_dir(self.cond, section)

    def markers_dir(self, section: str) -> str:
        """e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB/Markers``"""
        return self._p.markers_dir(self.cond, section)

    def extload_dir(self, section: str) -> str:
        """e.g. ``…/Asymmetric/SUB2/7kg_10bpm/AB/ExtLoad``"""
        return self._p.extload_dir(self.cond, section)

    def ik_dir(self, section: str, suffix: str = "") -> str:
        return self._p.ik_dir(self.cond, section, suffix)

    def bk_dir(self, section: str) -> str:
        return self._p.bk_dir(self.cond, section)

    def id_dir(self, section: str, app: str) -> str:
        return self._p.id_dir(self.cond, section, app)

    def so_dir(self, section: str, app: str) -> str:
        return self._p.so_dir(self.cond, section, app)

    def jr_dir(self, section: str, app: str) -> str:
        return self._p.jr_dir(self.cond, section, app)

    def so_troubleshoot_dir(self, section: str, app: str, approach: str,
                            *, create: bool = True) -> str:
        return self._p.so_troubleshoot_dir(self.cond, section, app, approach,
                                           create=create)

    def wrap_fbp_model_path(self, seg: str, app: str, *,
                            create: bool = True) -> str:
        """트라이얼 전용 osim (Chest wrap 근육 경로를 관절각 함수로 대체).

        e.g. ``…/SO_MeasuredEHF/troubleshoot_so/wrap_fbp/
        SUB8_15kg_16bpm_4CA_MeasuredEHF_WrapFBP.osim``
        """
        d = self.so_troubleshoot_dir(self.seg_to_section(seg), app,
                                     "wrap_fbp", create=create)
        return os.path.join(d, f"{self.sub_label}_{self.cond}_{seg}_{app}_WrapFBP.osim")

    def wrap_fbp_record_path(self, seg: str, app: str) -> str:
        """트라이얼 전용 osim 옆의 복구 기록 JSON."""
        return self.wrap_fbp_model_path(seg, app).replace(
            "_WrapFBP.osim", "_wrap_fbp_record.json")

    def so_partial_path(self, seg: str, app: str, so_type: str,
                        tag: str, approach: str) -> str:
        """미완성 SO 조각 파일 (정규 결과로 합쳐지기 전).

        e.g. ``…/SO_HeavyHand/troubleshoot_so/rerun_freeze/
        SUB8_7kg_10bpm_1AB_HeavyHand_StaticOptimization_force.front.sto``
        """
        name = self._p.so_name(self.cond, seg, app, so_type)
        stem, ext = os.path.splitext(name)
        d = self.so_troubleshoot_dir(self.seg_to_section(seg), app, approach)
        return os.path.join(d, f"{stem}.{tag}{ext}")

    def analysis_dir(self, *parts: str) -> str:
        """Compat helper → prefer ``ricto_*`` paths."""
        return self._p.analysis_dir(*parts)

    def ricto_timeseries_path(self, seg: str) -> str:
        return os.path.join(
            self._p.ricto_timeseries_dir(self.cond),
            f"{self.sub_label}_{self.cond}_{seg}_RiCTO_timeseries.csv",
        )

    def ricto_plot_path(self, seg: str, tag: str = "overview") -> str:
        return os.path.join(
            self._p.ricto_timeseries_dir(self.cond),
            "plots",
            f"{self.sub_label}_{self.cond}_{seg}_RiCTO_{tag}.png",
        )

    def ricto_report_path(self) -> str:
        return self._p.ricto_report_path()

    # ── 전체 경로 (seg → section 자동 추출) ─────────────────────

    def trc_path(self, seg: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.markers_dir(section),
                            self._p.trc_name(self.cond, seg))

    def extload_path(self, seg: str, app: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.extload_dir(section),
                            self._p.extload_name(self.cond, seg, app))

    def setup_extload_path(self, seg: str, app: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.extload_dir(section),
                            self._p.setup_extload_name(self.cond, seg, app))

    def ik_path(self, seg: str, suffix: str = "") -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.ik_dir(section, suffix),
                            self._p.ik_name(self.cond, seg, suffix))

    def setup_ik_path(self, seg: str, suffix: str = "") -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.ik_dir(section, suffix),
                            self._p.setup_ik_name(self.cond, seg, suffix))

    def bk_path(self, seg: str, bk_type: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.bk_dir(section),
                            self._p.bk_name(self.cond, seg, bk_type))

    def setup_bk_path(self, seg: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.bk_dir(section),
                            self._p.setup_bk_name(self.cond, seg))

    def id_path(self, seg: str, app: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.id_dir(section, app),
                            self._p.id_name(self.cond, seg, app))

    def setup_id_path(self, seg: str, app: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.id_dir(section, app),
                            self._p.setup_id_name(self.cond, seg, app))

    def so_path(self, seg: str, app: str, so_type: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.so_dir(section, app),
                            self._p.so_name(self.cond, seg, app, so_type))

    def setup_so_path(self, seg: str, app: str) -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.so_dir(section, app),
                            self._p.setup_so_name(self.cond, seg, app))

    def jr_path(self, seg: str, app: str, suffix: str = "") -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.jr_dir(section, app),
                            self._p.jr_name(self.cond, seg, app, suffix))

    def setup_jr_path(self, seg: str, app: str, suffix: str = "") -> str:
        section = self.seg_to_section(seg)
        return os.path.join(self.jr_dir(section, app),
                            self._p.setup_jr_name(self.cond, seg, app, suffix))

    # ── 일괄 ─────────────────────────────────────────────────

    def build_tree(self) -> None:
        """이 condition의 전체 디렉토리 트리 생성."""
        self._p.build_condition_tree(self.cond)
