#!/bin/bash
set -euo pipefail

# Run from anywhere; builds report/cs440_g20_nlbse_mt_rt_lg.pdf (next to its .tex).
# cd to the repo root, not report/: cs440_g20_nlbse_mt_rt_lg.tex reads figures from ../results/figures/,
# so the container has to see the whole repo.
cd "$(dirname "$0")/.."

TEX=cs440_g20_nlbse_team_draft.tex

# pdflatex, not lualatex: IEEEtran asks for Times (ptm), which lualatex silently swaps for Latin Modern
ENGINE=pdflatex

# Run containers as me (not root) so generated files stay mine; HOME=/tmp gives TeX a writable cache
DOCKER=(docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$(pwd)":/workdir -w /workdir/report)

# build IMAGE: run the engine twice so \ref, \cite and table numbers resolve.
# -halt-on-error makes a LaTeX error a non-zero exit instead of an interactive prompt.
build() {
    "${DOCKER[@]}" "$1" "$ENGINE" -interaction=nonstopmode -halt-on-error "$TEX" &&
    "${DOCKER[@]}" "$1" "$ENGINE" -interaction=nonstopmode -halt-on-error "$TEX"
}

# Lightweight image first, full TeX Live as the fallback.
if build blang/latex; then
    echo "Built with blang/latex"
else
    echo "blang/latex build failed, retrying with texlive/texlive" >&2
    build texlive/texlive
    echo "Built with texlive/texlive"
fi
