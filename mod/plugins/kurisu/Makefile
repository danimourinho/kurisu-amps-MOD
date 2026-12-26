#!/usr/bin/make -f
# DSP-only LV2 build. NAME = the bundle name; the binary is <NAME>_dsp.so.
NAME = kurisu
FILES_DSP = KurisuPlugin.cpp
include ../../dpf/Makefile.plugins.mk
# The builder passes NOOPT=true (-O2); the capture and convolution loops want -O3.
BUILD_CXX_FLAGS += -O3
# The Duo's compiler offers half-precision floats only when told their format.
ifeq ($(CPU_ARM32),true)
BUILD_CXX_FLAGS += -mfp16-format=ieee
endif
TARGETS = lv2_dsp
all: $(TARGETS)
