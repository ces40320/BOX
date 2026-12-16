#!/usr/bin/env Rscript
# LMM Q2 (RiCTO robustness) main model + TOST — LMM_Q2_PLAN §4.2–4.5 (W1-C skeleton).
# Run via Python: r_env.run_r("R/lmm_q2.R", [...])  (sets R_LIBS to jamovi bundle)
# Args:
#   --input CSV  --dv COL  --out-dir DIR  --delta VALUE  [--prefix STR] [--kr] [--model main|bias]
# Input: §3.1 long table (one row = sub x cond x seg x hand).

suppressPackageStartupMessages({
  library(lme4); library(lmerTest); library(emmeans)
})

# ---------------------------------------------------------------- args
parse_args <- function(argv) {
  out <- list(prefix = "q2", kr = FALSE, model = "main", delta = NA_real_)
  i <- 1
  while (i <= length(argv)) {
    a <- argv[i]
    if (a == "--kr") { out$kr <- TRUE; i <- i + 1; next }
    if (!startsWith(a, "--") || i == length(argv)) stop("Bad argument: ", a)
    out[[gsub("-", "_", sub("^--", "", a))]] <- argv[i + 1]
    i <- i + 2
  }
  for (k in c("input", "dv", "out_dir")) if (is.null(out[[k]])) stop("Missing --", gsub("_", "-", k))
  out$delta <- as.numeric(out$delta)
  if (out$model == "main" && (!is.finite(out$delta) || out$delta <= 0)) stop("--delta must be a positive number")
  out
}

# ---------------------------------------------------------------- data
read_q2 <- function(path, dv) {
  d <- read.csv(path, stringsAsFactors = FALSE)
  need <- c("sub", "cond", "seg", "cond_seg", "section", "hand", "tempo_bpm", "load_level",
            "height_z", "bodymass_z")
  miss <- setdiff(need, names(d))
  if (length(miss)) stop("Input missing columns: ", paste(miss, collapse = ", "))
  d$tempo_bpm  <- factor(as.character(d$tempo_bpm), levels = c("10", "16"))
  d$load_level <- factor(d$load_level, levels = c("light", "heavy"))
  d$section    <- factor(d$section, levels = c("AB", "BC", "CA"))
  d$hand       <- factor(d$hand, levels = c("L", "R"))
  for (f in c("tempo_bpm", "load_level", "section", "hand")) {
    if (anyNA(d[[f]])) stop("Unexpected level(s) in ", f)
    contrasts(d[[f]]) <- contr.sum(nlevels(d[[f]]))
  }
  for (f in c("sub", "cond", "cond_seg")) d[[f]] <- factor(d[[f]])
  if (!is.null(dv) && dv %in% names(d)) {
    n0 <- nrow(d); d <- d[is.finite(d[[dv]]), ]
    if (nrow(d) < n0) message(sprintf("Dropped %d rows with non-finite %s", n0 - nrow(d), dv))
  }
  d
}

# ---------------------------------------------------------------- fit + singular reduction
FIXED_MAIN <- "tempo_bpm * load_level * section + hand + hand:section + height_z + bodymass_z"
RE_ALL  <- c("(1 | sub)", "(1 | sub:cond)", "(1 | sub:section)", "(1 | sub:hand)", "(1 | sub:cond_seg)")
RE_DROP <- c("(1 | sub:hand)", "(1 | sub:section)")   # pre-registered order (§4.2)

fit_with_reduction <- function(d, dv, fixed, re_all, re_drop, log_path) {
  re <- re_all; log <- list(); m <- NULL
  for (step in 0:length(re_drop)) {
    if (step > 0) re <- setdiff(re, re_drop[step])
    f <- as.formula(paste(dv, "~", fixed, "+", paste(re, collapse = " + ")))
    t0 <- Sys.time()
    m <- lmerTest::lmer(f, data = d, REML = TRUE)
    sing <- isSingular(m, tol = 1e-4)
    log[[length(log) + 1]] <- data.frame(
      step = step, dropped = if (step == 0) "" else re_drop[step],
      random = paste(re, collapse = " + "), singular = sing,
      converge_msgs = paste(m@optinfo$conv$lme4$messages, collapse = " | "),
      fit_sec = round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 2))
    if (!sing) break
  }
  lg <- do.call(rbind, log)
  if (tail(lg$singular, 1)) warning("Model still singular after pre-registered reduction; kept as is (logged).")
  write.csv(lg, log_path, row.names = FALSE)
  m
}

# ---------------------------------------------------------------- outputs
var_components <- function(m) {
  vc <- as.data.frame(VarCorr(m))
  data.frame(component = vc$grp, variance = vc$vcov, sd = vc$sdcor,
             proportion = vc$vcov / sum(vc$vcov))
}

emm_table <- function(m, spec, df_method) {
  e <- emmeans(m, spec, lmer.df = df_method)
  as.data.frame(summary(e, level = 0.95, infer = c(TRUE, FALSE)))
}

# Verdict (CI-location 4-class, §4.3).  # ASSUMPTION: rule set chosen here, check vs plan wording
#  equivalent            : 90% CI inside (-D, D) and 95% CI contains 0
#  significant-but-negligible: 90% CI inside (-D, D) and 95% CI excludes 0
#  meaningful difference : 95% CI excludes 0 and 90% CI not inside (-D, D)
#  inconclusive          : 95% CI contains 0 and 90% CI not inside (-D, D)
verdict <- function(lo90, hi90, lo95, hi95, D) {
  eq  <- lo90 > -D & hi90 < D
  sig <- lo95 > 0 | hi95 < 0
  ifelse(eq & !sig, "equivalent",
  ifelse(eq &  sig, "significant-but-negligible",
  ifelse(sig, "meaningful difference", "inconclusive")))
}

SEC_CON  <- list("BC - AB" = c(-1, 1, 0), "CA - AB" = c(-1, 0, 1), "CA - BC" = c(0, -1, 1))
TEMP_CON <- list("16 - 10" = c(-1, 1))
LOAD_CON <- list("heavy - light" = c(-1, 1))

con_table <- function(m, spec, by, method, factor_name, family, D, df_method) {
  e  <- emmeans(m, spec, by = by, lmer.df = df_method)
  cc <- contrast(e, method = method, adjust = "none")
  s90 <- as.data.frame(summary(cc, level = 0.90, infer = c(TRUE, TRUE)))
  s95 <- as.data.frame(confint(cc, level = 0.95))
  ci_lo <- grep("lower|LCL", names(s90), value = TRUE)[1]; ci_hi <- grep("upper|UCL", names(s90), value = TRUE)[1]
  out <- data.frame(family = family, factor = factor_name, contrast = s90$contrast,
                    by = if (is.null(by)) "" else do.call(paste, c(lapply(by, function(b) paste0(b, "=", s90[[b]])), sep = ",")),
                    estimate = s90$estimate, SE = s90$SE, df = s90$df,
                    lo90 = s90[[ci_lo]], hi90 = s90[[ci_hi]],
                    lo95 = s95[[ci_lo]], hi95 = s95[[ci_hi]], p_diff = s90$p.value,
                    delta = D, df_method = df_method, stringsAsFactors = FALSE)
  # TOST p = max of the two one-sided p's
  p_lo <- pt((out$estimate + D) / out$SE, out$df, lower.tail = FALSE)
  p_hi <- pt((out$estimate - D) / out$SE, out$df, lower.tail = TRUE)
  out$p_tost <- pmax(p_lo, p_hi)
  out$verdict <- verdict(out$lo90, out$hi90, out$lo95, out$hi95, D)
  out
}

tost_families <- function(m, D, df_method) {
  main <- rbind(
    con_table(m, ~ tempo_bpm,  NULL, TEMP_CON, "tempo",   "main", D, df_method),
    con_table(m, ~ load_level, NULL, LOAD_CON, "load",    "main", D, df_method),
    con_table(m, ~ section,    NULL, SEC_CON,  "section", "main", D, df_method))
  aux <- rbind(
    con_table(m, ~ section,    c("tempo_bpm", "load_level"), SEC_CON, "section", "aux_simple", D, df_method),
    con_table(m, ~ tempo_bpm,  "section", TEMP_CON, "tempo", "aux_simple", D, df_method),
    con_table(m, ~ load_level, "section", LOAD_CON, "load",  "aux_simple", D, df_method))
  # Demotion rule (§4.3): any simple-effect 90% CI outside ±D -> marginal TOST not used for X
  out90 <- !(aux$lo90 > -D & aux$hi90 < D)
  dem <- tapply(out90, aux$factor, any)
  main$demoted_to_simple <- as.logical(dem[main$factor])
  aux$demoted_to_simple  <- as.logical(dem[aux$factor])
  # IUT global claim per family (no multiplicity correction; Berger 1982, D17)
  fam_all_eq <- function(x) all(x$lo90 > -D & x$hi90 < D)
  attr(main, "iut") <- data.frame(family = c("main", "aux_simple"),
                                  all_within_delta = c(fam_all_eq(main), fam_all_eq(aux)),
                                  df_method = df_method)
  rbind(main, aux) -> res; attr(res, "iut") <- attr(main, "iut"); res
}

diagnostics <- function(m, d, out, pre) {
  r <- resid(m); fv <- fitted(m)
  png(file.path(out, paste0(pre, "_diag_resid_qq.png")), 900, 900, res = 130)
  qqnorm(r, main = "Residual QQ"); qqline(r, col = 2); dev.off()
  png(file.path(out, paste0(pre, "_diag_resid_fitted.png")), 1000, 800, res = 130)
  plot(fv, r, pch = 16, cex = 0.4, col = rgb(0, 0, 0, 0.4), xlab = "Fitted", ylab = "Residual",
       main = "Residual vs fitted"); abline(h = 0, col = 2); lines(lowess(fv, r), col = 4); dev.off()
  re <- ranef(m); k <- length(re)
  png(file.path(out, paste0(pre, "_diag_ranef_qq.png")), 450 * min(k, 3), 450 * ceiling(k / 3), res = 110)
  par(mfrow = c(ceiling(k / 3), min(k, 3)))
  for (g in names(re)) { v <- re[[g]][, 1]; qqnorm(v, main = paste("RE QQ:", g)); qqline(v, col = 2) }
  dev.off()
  d$.resid <- r
  agg <- aggregate(.resid ~ cond + section + hand, data = d, FUN = function(x) c(n = length(x), var = var(x)))
  data.frame(agg[, 1:3], n = agg$.resid[, "n"], resid_var = agg$.resid[, "var"])
}

# ---------------------------------------------------------------- main model
run_main <- function(a) {
  d <- read_q2(a$input, a$dv)
  if (!a$dv %in% names(d)) stop("DV column not found: ", a$dv)
  out <- a$out_dir; pre <- a$prefix; P <- function(x) file.path(out, paste0(pre, "_", x))
  emm_options(lmerTest.limit = Inf, pbkrtest.limit = Inf)

  m <- fit_with_reduction(d, a$dv, FIXED_MAIN, RE_ALL, RE_DROP, P("singular_log.csv"))
  saveRDS(m, P("model.rds"))

  an <- anova(m, type = 3, ddf = "Satterthwaite")
  write.csv(data.frame(term = rownames(an), as.data.frame(an), df_method = "satterthwaite", check.names = FALSE),
            P("anova_satterthwaite.csv"), row.names = FALSE)
  write.csv(var_components(m), P("variance_components.csv"), row.names = FALSE)
  write.csv(emm_table(m, ~ tempo_bpm * load_level * section, "satterthwaite"), P("emm_tempo_load_section.csv"), row.names = FALSE)
  write.csv(emm_table(m, ~ hand * section, "satterthwaite"), P("emm_hand_section.csv"), row.names = FALSE)
  tt <- tost_families(m, a$delta, "satterthwaite")
  write.csv(tt, P("tost_satterthwaite.csv"), row.names = FALSE)
  write.csv(attr(tt, "iut"), P("tost_iut_satterthwaite.csv"), row.names = FALSE)
  write.csv(diagnostics(m, d, out, pre), P("resid_var_by_condition.csv"), row.names = FALSE)

  if (a$kr) {
    t0 <- Sys.time()
    ank <- anova(m, type = 3, ddf = "Kenward-Roger")
    t1 <- Sys.time()
    ttk <- tost_families(m, a$delta, "kenward-roger")
    t2 <- Sys.time()
    write.csv(data.frame(term = rownames(ank), as.data.frame(ank), df_method = "kenward-roger", check.names = FALSE),
              P("anova_kr.csv"), row.names = FALSE)
    write.csv(ttk, P("tost_kr.csv"), row.names = FALSE)
    write.csv(attr(ttk, "iut"), P("tost_iut_kr.csv"), row.names = FALSE)
    write.csv(data.frame(step = c("anova_KR", "tost_KR"), n_obs = nobs(m),
                         seconds = round(c(difftime(t1, t0, units = "secs"), difftime(t2, t1, units = "secs")), 2)),
              P("kr_timing.csv"), row.names = FALSE)
  }
  writeLines(capture.output(print(summary(m)), sessionInfo()), P("model_summary.txt"))
  message("Done: ", out)
}

# ---------------------------------------------------------------- §4.5 bias model (exploratory)
# DV: bias_diff_LR (L − R within cycle). If --dv is absent but bias_Vertical_Nkg exists, it is derived.
FIXED_BIAS <- "section + tempo_bpm + load_level + section:tempo_bpm + section:load_level"
RE_BIAS    <- c("(1 | sub)", "(1 | sub:cond)", "(1 | sub:section)")
run_bias <- function(a) {
  d <- read_q2(a$input, NULL)
  if (!a$dv %in% names(d)) {
    src <- "bias_Vertical_Nkg"
    if (!src %in% names(d)) stop("Neither ", a$dv, " nor ", src, " in input")
    w <- reshape(d[, c("cond_seg", "hand", src)], idvar = "cond_seg", timevar = "hand", direction = "wide")
    w[[a$dv]] <- w[[paste0(src, ".L")]] - w[[paste0(src, ".R")]]
    d <- merge(unique(d[d$hand == "L", setdiff(names(d), c("hand", src))]), w[, c("cond_seg", a$dv)], by = "cond_seg")
  }
  d <- d[is.finite(d[[a$dv]]), ]
  out <- a$out_dir; P <- function(x) file.path(out, paste0(a$prefix, "_", x))
  m <- fit_with_reduction(d, a$dv, FIXED_BIAS, RE_BIAS, character(0), P("singular_log.csv"))
  an <- anova(m, type = 3, ddf = "Satterthwaite")
  write.csv(data.frame(term = rownames(an), as.data.frame(an), check.names = FALSE), P("anova_satterthwaite.csv"), row.names = FALSE)
  write.csv(var_components(m), P("variance_components.csv"), row.names = FALSE)
  write.csv(emm_table(m, ~ section, "satterthwaite"), P("emm_section_LminusR.csv"), row.names = FALSE)
  message("Done (bias): ", out)
}

a <- parse_args(commandArgs(trailingOnly = TRUE))
dir.create(a$out_dir, recursive = TRUE, showWarnings = FALSE)
if (a$model == "main") run_main(a) else if (a$model == "bias") run_bias(a) else stop("--model must be main|bias")
