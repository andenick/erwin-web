# Erwin Anu replication package — run chain
# Key-free lanes only; use `make full` when BEA_API_KEY is exported.

PY ?= python

keyfree: bundlers downloaders
	$(PY) scripts/P01_harmonise.py
	$(PY) scripts/V01_validate.py || true

full: keyfree
	$(PY) scripts/L06_fetch_bea_nipa.py
	$(PY) scripts/L07_fetch_bea_profit_inputs.py
	$(PY) scripts/P01_harmonise.py
	$(PY) scripts/P02_compute_profit_rates.py
	$(PY) scripts/V01_validate.py

downloaders:
	$(PY) scripts/L01_fetch_fred_defense.py
	$(PY) scripts/L02_fetch_wdi_military.py
	$(PY) scripts/L03_fetch_sipri_milex.py
	$(PY) scripts/L04_fetch_sipri_arms_industry.py
	$(PY) scripts/L05_fetch_dod_budget.py
	$(PY) scripts/L08_fetch_bls_defense_employment.py
	$(PY) scripts/L09_fetch_nato.py
	$(PY) scripts/L10_fetch_omb.py

bundlers:
	$(PY) scripts/L12_load_bundled_inputs.py

validate:
	$(PY) scripts/V01_validate.py

clean:
	rm -rf data/raw/* data/processed/* data/final/*
	touch data/raw/.gitkeep data/processed/.gitkeep data/final/.gitkeep

.PHONY: keyfree full downloaders bundlers validate clean
