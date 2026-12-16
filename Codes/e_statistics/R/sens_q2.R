# Q2 sensitivity models (W2-C2, LMM_Q2_PLAN §4.6). Uses the FINAL random structure of the
# main model (last row of {main_prefix}_singular_log.csv) — no new reduction here.
#   Rscript sens_q2.R --input CSV --dv COL --main-dir DIR --main-prefix STR --delta VALUE --out-dir DIR --prefix STR
suppressPackageStartupMessages({library(lme4); library(lmerTest); library(emmeans)})
argv <- commandArgs(trailingOnly = TRUE)
a <- list(); for (i in seq(1, length(argv), 2)) a[[gsub("-", "_", sub("^--", "", argv[i]))]] <- argv[i + 1]
D <- as.numeric(a$delta); dir.create(a$out_dir, showWarnings = FALSE, recursive = TRUE)
P <- function(x) file.path(a$out_dir, paste0(a$prefix, "_", x))
options(contrasts = c("contr.sum", "contr.poly")); emm_options(lmerTest.limit = Inf)

d <- read.csv(a$input, stringsAsFactors = FALSE)
# same level order as lmm_q2.R (contrast labels depend on it)
d$tempo_bpm <- factor(as.character(d$tempo_bpm), levels = c("10", "16"))
d$load_level <- factor(d$load_level, levels = c("light", "heavy"))
d$section <- factor(d$section, levels = c("AB", "BC", "CA"))
d$hand <- factor(d$hand, levels = c("L", "R"))
if (anyNA(d[c("tempo_bpm", "load_level", "section", "hand")])) stop("unexpected factor level")
for (f in c("sub", "cond", "cond_seg")) d[[f]] <- factor(d[[f]])
lg <- read.csv(file.path(a$main_dir, paste0(a$main_prefix, "_singular_log.csv")), stringsAsFactors = FALSE)
RE <- lg$random[nrow(lg)]
cat("random structure from main model:", RE, "\n")
sing <- list()

# --- B: relative load split within/between (D4); bodymass_z excluded (collinear with between)
fB <- as.formula(paste(a$dv, "~ tempo_bpm * mass_norm_within * section + mass_norm_between + hand + hand:section + height_z +", RE))
mB <- lmer(fB, data = d, REML = TRUE)
sing$B <- isSingular(mB)
an <- anova(mB, ddf = "Satterthwaite")
write.csv(data.frame(term = rownames(an), as.data.frame(an), check.names = FALSE), P("B_anova.csv"), row.names = FALSE)
cf <- summary(mB)$coefficients
write.csv(data.frame(term = rownames(cf), cf, check.names = FALSE), P("B_coef.csv"), row.names = FALSE)

# --- log model: contrasts as ratios; ratio margin 1 ± Δ / mean(DV)  (E4, provisional)
d$logdv <- log(d[[a$dv]])
fL <- as.formula(paste("logdv ~ tempo_bpm * load_level * section + hand + hand:section + height_z + bodymass_z +", RE))
mL <- lmer(fL, data = d, REML = TRUE)
sing$log <- isSingular(mL)
mr <- D / mean(d[[a$dv]]); lo_m <- log(1 - mr); hi_m <- log(1 + mr)
con <- list(list(~tempo_bpm, list("16 / 10" = c(-1, 1)), "tempo"),
            list(~load_level, list("heavy / light" = c(-1, 1)), "load"),
            list(~section, list("BC / AB" = c(-1, 1, 0), "CA / AB" = c(-1, 0, 1), "CA / BC" = c(0, -1, 1)), "section"))
rows <- lapply(con, function(cc) {
  s90 <- as.data.frame(confint(contrast(emmeans(mL, cc[[1]]), method = cc[[2]]), level = 0.90))
  s95 <- as.data.frame(confint(contrast(emmeans(mL, cc[[1]]), method = cc[[2]]), level = 0.95))
  data.frame(factor = cc[[3]], contrast = s90$contrast, ratio = exp(s90$estimate),
             lo90 = exp(s90$lower.CL), hi90 = exp(s90$upper.CL), lo95 = exp(s95$lower.CL), hi95 = exp(s95$upper.CL),
             margin_lo = 1 - mr, margin_hi = 1 + mr,
             within_margin_90 = s90$lower.CL > lo_m & s90$upper.CL < hi_m)
})
write.csv(do.call(rbind, rows), P("log_ratio_tost.csv"), row.names = FALSE)
write.csv(data.frame(model = names(sing), singular = unlist(sing), random = RE), P("singular.csv"), row.names = FALSE)
png(P("log_diag_resid_fitted.png"), 1000, 800, res = 130)
plot(fitted(mL), resid(mL), pch = 16, cex = 0.4, xlab = "Fitted (log)", ylab = "Residual"); abline(h = 0, col = 2); dev.off()
cat("done\n")
