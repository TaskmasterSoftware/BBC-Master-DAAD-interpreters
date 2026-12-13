CA65 ?= ca65
LD65 ?= ld65

BUILD_DIR := ../../generated-artifacts
CONFIG := master128_bootstrap.cfg
BOOTSTRAP_OBJECT := $(BUILD_DIR)/master128_bootstrap.o
BOOTSTRAP_IMAGE := $(BUILD_DIR)/master128_bootstrap.bin
BOOTSTRAP_MAP := $(BUILD_DIR)/master128_bootstrap.map
SKELETON_SOURCE := master128_interpreter_skeleton.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_fill_workspace.inc master128_shading.inc
SKELETON_OBJECT := $(BUILD_DIR)/master128_interpreter_skeleton.o
SKELETON_IMAGE := $(BUILD_DIR)/master128_interpreter_skeleton.bin
SKELETON_MAP := $(BUILD_DIR)/master128_interpreter_skeleton.map
ENGLISH_OBJECT := $(BUILD_DIR)/master128_interpreter_english.o
ENGLISH_IMAGE := $(BUILD_DIR)/master128_interpreter_english.bin
ENGLISH_MAP := $(BUILD_DIR)/master128_interpreter_english.map
SPANISH_OBJECT := $(BUILD_DIR)/master128_interpreter_spanish.o
SPANISH_IMAGE := $(BUILD_DIR)/master128_interpreter_spanish.bin
SPANISH_MAP := $(BUILD_DIR)/master128_interpreter_spanish.map
V3_ENGLISH_OBJECT := $(BUILD_DIR)/master128_interpreter_v3text_english.o
V3_ENGLISH_IMAGE := $(BUILD_DIR)/master128_interpreter_v3text_english.bin
V3_ENGLISH_MAP := $(BUILD_DIR)/master128_interpreter_v3text_english.map
V3_SPANISH_OBJECT := $(BUILD_DIR)/master128_interpreter_v3text_spanish.o
V3_SPANISH_IMAGE := $(BUILD_DIR)/master128_interpreter_v3text_spanish.bin
V3_SPANISH_MAP := $(BUILD_DIR)/master128_interpreter_v3text_spanish.map
V3_RASTER_ENGLISH_OBJECT := $(BUILD_DIR)/master128_interpreter_v3raster_english.o
V3_RASTER_ENGLISH_IMAGE := $(BUILD_DIR)/master128_interpreter_v3raster_english.bin
V3_RASTER_ENGLISH_MAP := $(BUILD_DIR)/master128_interpreter_v3raster_english.map
V3_RASTER_SPANISH_OBJECT := $(BUILD_DIR)/master128_interpreter_v3raster_spanish.o
V3_RASTER_SPANISH_IMAGE := $(BUILD_DIR)/master128_interpreter_v3raster_spanish.bin
V3_RASTER_SPANISH_MAP := $(BUILD_DIR)/master128_interpreter_v3raster_spanish.map
SPLIT_DIAG_OBJECT := $(BUILD_DIR)/master128_v3_split_diag.o
SPLIT_DIAG_IMAGE := $(BUILD_DIR)/master128_v3_split_diag.bin
SPLIT_DIAG_LABELS := $(BUILD_DIR)/master128_v3_split_diag.lbl
CHECK := check_master128_budget.py
BPLUS_CHECK := check_bplus128_budget.py
BPLUS_PROFILE_NAMES := interpreter_english interpreter_spanish \
	interpreter_v3text_english interpreter_v3text_spanish \
	interpreter_v3raster_english interpreter_v3raster_spanish
BPLUS_PROFILE_TARGETS := bplus128-english bplus128-spanish \
	bplus128-v3text-english bplus128-v3text-spanish \
	bplus128-v3raster-english bplus128-v3raster-spanish

.PHONY: bootstrap mode129 skeleton interpreter english spanish profiles \
	v3text-english v3text-spanish v3text-profiles \
	v3raster-english v3raster-spanish v3raster-profiles \
	bplus128-english bplus128-spanish bplus128-profiles \
	bplus128-v3text-english bplus128-v3text-spanish bplus128-v3text-profiles \
	bplus128-v3raster-english bplus128-v3raster-spanish bplus128-v3raster-profiles \
	base-disks base-bplus-disk split-diag clean

base-disks:
	python3 ../../tools/build_master128_base_disks.py

base-bplus-disk:
	python3 ../../tools/build_bplus128_base_disk.py

bootstrap: $(BOOTSTRAP_IMAGE)

$(BOOTSTRAP_IMAGE): master128_bootstrap.s $(CONFIG)
	$(CA65) --cpu 6502 -o $(BOOTSTRAP_OBJECT) $<
	$(LD65) -C $(CONFIG) -o $@ -m $(BOOTSTRAP_MAP) $(BOOTSTRAP_OBJECT)
	python3 -c 'from pathlib import Path; p=Path("$@"); n=p.stat().st_size; assert 0 < n <= 0x5400, f"image exceeds resident allocation target: {n:#x}"; print(f"Built {p}: {n:#06x} bytes at &0E00.")'

mode129: $(SKELETON_IMAGE)

# Keep both historical entry points while exposing the renderer profile.
skeleton interpreter: mode129

english: $(ENGLISH_IMAGE)

spanish: $(SPANISH_IMAGE)

profiles: english spanish

v3text-english: $(V3_ENGLISH_IMAGE)

v3text-spanish: $(V3_SPANISH_IMAGE)

v3text-profiles: v3text-english v3text-spanish

v3raster-english: $(V3_RASTER_ENGLISH_IMAGE)

v3raster-spanish: $(V3_RASTER_SPANISH_IMAGE)

v3raster-profiles: v3raster-english v3raster-spanish

bplus128-english: $(BUILD_DIR)/bplus128_interpreter_english.bin

bplus128-spanish: $(BUILD_DIR)/bplus128_interpreter_spanish.bin

bplus128-v3text-english: $(BUILD_DIR)/bplus128_interpreter_v3text_english.bin

bplus128-v3text-spanish: $(BUILD_DIR)/bplus128_interpreter_v3text_spanish.bin

bplus128-v3text-profiles: bplus128-v3text-english bplus128-v3text-spanish

bplus128-v3raster-english: $(BUILD_DIR)/bplus128_interpreter_v3raster_english.bin

bplus128-v3raster-spanish: $(BUILD_DIR)/bplus128_interpreter_v3raster_spanish.bin

bplus128-v3raster-profiles: bplus128-v3raster-english bplus128-v3raster-spanish

bplus128-profiles: $(BUILD_DIR)/bplus128_interpreter_english.bin \
	$(BUILD_DIR)/bplus128_interpreter_spanish.bin \
	$(BUILD_DIR)/bplus128_interpreter_v3text_english.bin \
	$(BUILD_DIR)/bplus128_interpreter_v3text_spanish.bin \
	$(BUILD_DIR)/bplus128_interpreter_v3raster_english.bin \
	$(BUILD_DIR)/bplus128_interpreter_v3raster_spanish.bin

split-diag: $(SPLIT_DIAG_IMAGE)

$(SPLIT_DIAG_OBJECT): master128_v3_split_diag.s
	$(CA65) --cpu 6502 -o $@ $<

$(SPLIT_DIAG_IMAGE): $(SPLIT_DIAG_OBJECT) master128_v3_split_diag.cfg Makefile
	$(LD65) -C master128_v3_split_diag.cfg -o $@ -Ln $(SPLIT_DIAG_LABELS) $<
	python3 -c 'from pathlib import Path; p=Path("$@"); n=p.stat().st_size; assert 0 < n < 0x1000; print(f"Built {p}: {n} bytes at &0E00.")'

$(ENGLISH_OBJECT): master128_interpreter_english.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_fill_workspace.inc master128_shading.inc
	$(CA65) --cpu 6502 -o $@ $<

$(ENGLISH_IMAGE): $(ENGLISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(ENGLISH_MAP) -Ln $(@:.bin=.lbl) $(ENGLISH_OBJECT)
	python3 $(CHECK) $(ENGLISH_MAP)

$(SPANISH_OBJECT): master128_interpreter_spanish.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_fill_workspace.inc master128_shading.inc
	$(CA65) --cpu 6502 -o $@ $<

$(SPANISH_IMAGE): $(SPANISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(SPANISH_MAP) -Ln $(@:.bin=.lbl) $(SPANISH_OBJECT)
	python3 $(CHECK) $(SPANISH_MAP)

$(V3_ENGLISH_OBJECT): master128_interpreter_v3text_english.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_xmes.inc
	$(CA65) --cpu 6502 -o $@ $<

$(V3_ENGLISH_IMAGE): $(V3_ENGLISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(V3_ENGLISH_MAP) -Ln $(@:.bin=.lbl) $(V3_ENGLISH_OBJECT)
	python3 $(CHECK) $(V3_ENGLISH_MAP)

$(V3_SPANISH_OBJECT): master128_interpreter_v3text_spanish.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_xmes.inc
	$(CA65) --cpu 6502 -o $@ $<

$(V3_SPANISH_IMAGE): $(V3_SPANISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(V3_SPANISH_MAP) -Ln $(@:.bin=.lbl) $(V3_SPANISH_OBJECT)
	python3 $(CHECK) $(V3_SPANISH_MAP)

$(V3_RASTER_ENGLISH_OBJECT): master128_interpreter_v3raster_english.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_xmes.inc master128_raster_output.inc master128_lzss.inc
	$(CA65) --cpu 6502 -o $@ $<

$(V3_RASTER_ENGLISH_IMAGE): $(V3_RASTER_ENGLISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(V3_RASTER_ENGLISH_MAP) -Ln $(@:.bin=.lbl) $(V3_RASTER_ENGLISH_OBJECT)
	python3 $(CHECK) $(V3_RASTER_ENGLISH_MAP)

$(V3_RASTER_SPANISH_OBJECT): master128_interpreter_v3raster_spanish.s master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_xmes.inc master128_raster_output.inc master128_lzss.inc
	$(CA65) --cpu 6502 -o $@ $<

$(V3_RASTER_SPANISH_IMAGE): $(V3_RASTER_SPANISH_OBJECT) $(CONFIG) $(CHECK) Makefile
	$(LD65) -C $(CONFIG) -o $@ -m $(V3_RASTER_SPANISH_MAP) -Ln $(@:.bin=.lbl) $(V3_RASTER_SPANISH_OBJECT)
	python3 $(CHECK) $(V3_RASTER_SPANISH_MAP)

define BPLUS_PROFILE_RULE
BPLUS_$(1)_SOURCE := bplus128_$(1).s
BPLUS_$(1)_OBJECT := $(BUILD_DIR)/bplus128_$(1).o
BPLUS_$(1)_IMAGE := $(BUILD_DIR)/bplus128_$(1).bin
BPLUS_$(1)_MAP := $(BUILD_DIR)/bplus128_$(1).map
BPLUS_$(1)_CFG := $(BUILD_DIR)/bplus128_$(1).cfg

$$(BPLUS_$(1)_OBJECT): $$(BPLUS_$(1)_SOURCE) master128_interpreter.s master128_windows.inc master128_fill.inc master128_text_font.inc master128_extensions.inc master128_fill_workspace.inc master128_shading.inc master128_xmes.inc master128_raster_output.inc master128_lzss.inc | $$(BUILD_DIR)
	$$(CA65) --cpu 6502 -o $$@ $$<

$$(BPLUS_$(1)_CFG): bplus128_interpreter.cfg.in | $$(BUILD_DIR)
	sed 's|@PROFILE@|$(1)|g' $$< > $$@

$$(BPLUS_$(1)_IMAGE): $$(BPLUS_$(1)_OBJECT) $$(BPLUS_$(1)_CFG) $$(BPLUS_CHECK) Makefile
	$$(LD65) -C $$(BPLUS_$(1)_CFG) -o $$@ -m $$(BPLUS_$(1)_MAP) -Ln $$(@:.bin=.lbl) $$(BPLUS_$(1)_OBJECT)
	python3 $$(BPLUS_CHECK) $$(BPLUS_$(1)_MAP)
endef

$(eval $(call BPLUS_PROFILE_RULE,interpreter_english))
$(eval $(call BPLUS_PROFILE_RULE,interpreter_spanish))
$(eval $(call BPLUS_PROFILE_RULE,interpreter_v3text_english))
$(eval $(call BPLUS_PROFILE_RULE,interpreter_v3text_spanish))
$(eval $(call BPLUS_PROFILE_RULE,interpreter_v3raster_english))
$(eval $(call BPLUS_PROFILE_RULE,interpreter_v3raster_spanish))

$(SKELETON_IMAGE): $(SKELETON_SOURCE) master128_fill.inc $(CONFIG) $(CHECK) Makefile
	$(CA65) --cpu 6502 -o $(SKELETON_OBJECT) master128_interpreter_skeleton.s
	$(LD65) -C $(CONFIG) -o $@ -m $(SKELETON_MAP) -Ln $(@:.bin=.lbl) $(SKELETON_OBJECT)
	python3 $(CHECK) $(SKELETON_MAP)

# A source-only checkout has no generated-artifacts directory yet.
$(BUILD_DIR):
	mkdir -p "$@"

$(BOOTSTRAP_IMAGE) $(SKELETON_IMAGE) \
$(BOOTSTRAP_OBJECT) $(SKELETON_OBJECT) $(ENGLISH_OBJECT) $(SPANISH_OBJECT) \
$(V3_ENGLISH_OBJECT) $(V3_SPANISH_OBJECT) $(V3_RASTER_ENGLISH_OBJECT) \
$(V3_RASTER_SPANISH_OBJECT) $(SPLIT_DIAG_OBJECT): | $(BUILD_DIR)

clean:
	rm -f $(BOOTSTRAP_OBJECT) $(BOOTSTRAP_IMAGE) $(BOOTSTRAP_MAP) \
	$(SKELETON_OBJECT) $(SKELETON_IMAGE) $(SKELETON_MAP) \
	$(ENGLISH_OBJECT) $(ENGLISH_IMAGE) $(ENGLISH_MAP) \
	$(SPANISH_OBJECT) $(SPANISH_IMAGE) $(SPANISH_MAP) \
	$(V3_ENGLISH_OBJECT) $(V3_ENGLISH_IMAGE) $(V3_ENGLISH_MAP) \
	$(V3_SPANISH_OBJECT) $(V3_SPANISH_IMAGE) $(V3_SPANISH_MAP) \
	$(V3_RASTER_ENGLISH_OBJECT) $(V3_RASTER_ENGLISH_IMAGE) $(V3_RASTER_ENGLISH_MAP) \
	$(V3_RASTER_SPANISH_OBJECT) $(V3_RASTER_SPANISH_IMAGE) $(V3_RASTER_SPANISH_MAP) \
	$(foreach profile,$(BPLUS_PROFILE_NAMES),$(BUILD_DIR)/bplus128_$(profile).o $(BUILD_DIR)/bplus128_$(profile).bin $(BUILD_DIR)/bplus128_$(profile).map $(BUILD_DIR)/bplus128_$(profile).lbl $(BUILD_DIR)/bplus128_$(profile).cfg) \
	$(foreach profile,$(BPLUS_PROFILE_NAMES),$(BUILD_DIR)/bplus128_$(profile)_entry.bin $(BUILD_DIR)/bplus128_$(profile)_lowram.bin) \
	$(SPLIT_DIAG_OBJECT) $(SPLIT_DIAG_IMAGE) $(SPLIT_DIAG_LABELS)
