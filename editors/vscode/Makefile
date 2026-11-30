# Build helpers for the VS Code extension.

ifeq ($(OS),Windows_NT)
SHELL := cmd.exe
endif

NPM ?= npm
NODE ?= node

.DEFAULT_GOAL := package
.PHONY: help deps install compile test package clean

help:
	$(info Usage: make [target])
	$(info )
	$(info   make            Build the VSIX package)
	$(info   make deps       Install dependencies with npm ci)
	$(info   make install    Alias for make deps)
	$(info   make compile    Compile TypeScript)
	$(info   make test       Compile and run extension tests)
	$(info   make package    Build the VSIX package)
	$(info   make clean      Remove out/ and generated VSIX files)
	@$(NODE) -e "0"

deps: node_modules

install: deps

node_modules: package.json package-lock.json
	$(NPM) ci

compile: node_modules
	$(NPM) run compile

test: node_modules
	$(NPM) test

package: node_modules
	$(NPM) run package
	@echo VSIX built in this directory.

ifeq ($(OS),Windows_NT)
clean:
	-if exist out rmdir /s /q out
	-del /q *.vsix 2>NUL
else
clean:
	rm -rf out
	rm -f *.vsix
endif
