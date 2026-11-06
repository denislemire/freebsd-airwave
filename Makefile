# SPDX-License-Identifier: BSD-2-Clause
PREFIX?=/usr/local
PYTHON?=python3
all:
	$(PYTHON) -m compileall -q airwave

test:
	PYTHONPATH=. $(PYTHON) -m unittest discover -s tests -v

install:
	PREFIX=$(PREFIX) PYTHON=$(PYTHON) $(PYTHON) tools/install.py

.PHONY: all test install
