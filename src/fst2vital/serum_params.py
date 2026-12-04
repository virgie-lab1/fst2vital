"""Serum 1 parameter table indices and binary chunk offsets."""

from __future__ import annotations

# Decompressed Serum 1 chunk offsets
MOD_MATRIX_OFFSET = 0x0000
MOD_MATRIX_SLOTS = 16
MOD_SLOT_SIZE = 40

PARAM_TABLE_OFFSET = 0x3460
PARAM_COUNT = 281

OSC_A_WT_NAME_OFFSET = 0x3C08
OSC_B_WT_NAME_OFFSET = 0x3E08
NOISE_NAME_OFFSET = 0x4008

LFO_OFFSETS = (0x472C, 0x47B8, 0x4840, 0x48C8)
LFO_BLOCK_SIZE = 0x88

PRESET_NAME_OFFSET = 0x4970
AUTHOR_OFFSET = 0x49A0
COMMENTS_OFFSET = 0x49D0
MACRO_NAMES_OFFSET = 0x4A60
MACRO_NAME_STRIDE = 16
STANDARD_CHUNK_SIZE = 20704  # 0x50E0

# Complete 281-parameter table extracted from Xfer Serum 1
SERUM_PARAM_NAMES: tuple[str, ...] = (
    "MasterVol", "A Vol", "A Pan", "A Octave", "A Semi", "A Fine", "A Unison", "A UniDet",
    "A UniBlend", "A Warp", "A CoarsePit", "A WTPos", "A RandPhase", "A Phase",
    "B Vol", "B Pan", "B Octave", "B Semi", "B Fine", "B Unison", "B UniDet",
    "B UniBlend", "B Warp", "B CoarsePit", "B WTPos", "B RandPhase", "B Phase",
    "Noise Level", "Noise Pitch", "Noise Fine", "Noise RandPhase", "Noise Phase",
    "Sub Osc Level", "Sub Osc Pan",
    "Env1 Atk", "Env1 Hold", "Env1 Dec", "Env1 Sus", "Env1 Rel",
    "OscA>Fil", "OscB>Fil", "OscN>Fil", "OscS>Fil",
    "Fil Type", "Fil Cutoff", "Fil Reso", "Fil Driv", "Fil Var", "Fil Mix", "Fil Stereo",
    "Env2 Atk", "Env2 Hld", "Env2 Dec", "Env2 Sus", "Env2 Rel",
    "Env3 Atk", "Env3 Hld", "Env3 Dec", "Env3 Sus", "Env3 Rel",
    "LFO1 Rate", "LFO2 Rate", "LFO3 Rate", "LFO4 Rate",
    "PortTime", "PortCurve",
    "Chaos1 BPM", "Chaos2 BPM", "Chaos1 Rate", "Chaos2 Rate",
    "A curve1", "D curve1", "R curve1",
    "A curve2", "D curve2", "R curve2",
    "A curve3", "D curve3", "R curve3",
    "Mast.Tun",
    "Verb Wet", "VerbSize", "VerbPDly", "VerbLoCt", "VerbDamp", "VerbHiCt", "VerbWdth",
    "EQ FrqL", "EQ FrqH", "EQ Q L", "EQ Q H", "EQ VolL", "EQ VolH", "EQ TypL", "EQ TypH",
    "Dist_Wet", "Dist_Drv", "Dist_L/B/H", "Dist_Mode", "Dist_Freq", "Dist_BW", "Dist_PrePost",
    "Flg_Wet", "Flg_BPM_Sync", "Flg_Rate", "Flg_Dep", "Flg_Feed", "Flg_Stereo",
    "Phs_Wet", "Phs_BPM_Sync", "Phs_Rate", "Phs_Dpth", "Phs_Frq", "Phs_Feed", "Phs_Stereo",
    "Cho_Wet", "Cho_BPM_Sync", "Cho_Rate", "Cho_Dly", "Cho_Dly2", "Cho_Dep", "Cho_Feed", "Cho_Filt",
    "Dly_Wet", "Dly_Freq", "Dly_BW", "Dly_BPM_Sync", "Dly_Link", "Dly_TimL", "Dly_TimR",
    "Dly_Mode", "Dly_Feed", "Dly_Off L", "Dly_Off R",
    "Cmp_Thr", "Cmp_Rat", "Cmp_Att", "Cmp_Rel", "CmpGain", "CmpMBnd",
    "FX Fil Wet", "FX Fil Type", "FX Fil Freq", "FX Fil Reso", "FX Fil Drive", "FX Fil Var",
    "Hyp_Wet", "Hyp_Rate", "Hyp_Detune", "Hyp_Unison", "Hyp_Retrig", "HypDim_Size", "HypDim_Mix",
    "Dist Enable", "Flg Enable", "Phs Enable", "Cho Enable", "Dly Enable",
    "Comp Enable", "Rev Enable", "EQ Enable", "FX Fil Enable", "Hyp Enable",
    "OscAPitchTrack", "OscBPitchTrack", "Bend U", "Bend D",
    "WarpOscA", "WarpOscB", "SubOscShape", "SubOscOctave",
    "A Uni LR", "B Uni LR", "A Uni Warp", "B Uni Warp",
    "A Uni WTPos", "B Uni WTPos", "A Uni Stack", "B Uni Stack",
    "Mod 1 amt", "Mod 1 out", "Mod 2 amt", "Mod 2 out", "Mod 3 amt", "Mod 3 out",
    "Mod 4 amt", "Mod 4 out", "Mod 5 amt", "Mod 5 out", "Mod 6 amt", "Mod 6 out",
    "Mod 7 amt", "Mod 7 out", "Mod 8 amt", "Mod 8 out", "Mod 9 amt", "Mod 9 out",
    "Mod10 amt", "Mod10 out", "Mod11 amt", "Mod11 out", "Mod12 amt", "Mod12 out",
    "Mod13 amt", "Mod13 out", "Mod14 amt", "Mod14 out", "Mod15 amt", "Mod15 out",
    "Mod16 amt", "Mod16 out",
    "Osc A On", "Osc B On", "Osc N On", "Osc S On", "Filter On", "Amp.",
    "LFO1 smooth", "LFO2 smooth", "LFO3 smooth", "LFO4 smooth",
    "Mod17 amt", "Mod17 out", "Mod18 amt", "Mod18 out", "Mod19 amt", "Mod19 out",
    "Mod20 amt", "Mod20 out", "Mod21 amt", "Mod21 out", "Mod22 amt", "Mod22 out",
    "Mod23 amt", "Mod23 out", "Mod24 amt", "Mod24 out", "Mod25 amt", "Mod25 out",
    "Mod26 amt", "Mod26 out", "Mod27 amt", "Mod27 out", "Mod28 amt", "Mod28 out",
    "Mod29 amt", "Mod29 out", "Mod30 amt", "Mod30 out", "Mod31 amt", "Mod31 out",
    "Mod32 amt", "Mod32 out",
    "LFO5 Rate", "LFO6 Rate", "LFO7 Rate", "LFO8 Rate",
    "LFO5 smooth", "LFO6 smooth", "LFO7 smooth", "LFO8 smooth",
    "FX Fil Pan", "Comp_Wet", "CompMB L", "CompMB M", "CompMB H",
    "LFO1 Rise", "LFO2 Rise", "LFO3 Rise", "LFO4 Rise",
    "LFO5 Rise", "LFO6 Rise", "LFO7 Rise", "LFO8 Rise",
    "LFO1 Delay", "LFO2 Delay", "LFO3 Delay", "LFO4 Delay",
    "LFO5 Delay", "LFO6 Delay", "LFO7 Delay",
)

PARAM_INDEX: dict[str, int] = {name: i for i, name in enumerate(SERUM_PARAM_NAMES)}

# Serum modulation source IDs (common IDs from modulation matrix slots)
SERUM_MOD_SOURCES: dict[int, str] = {
    0: "none",
    1: "env_1",
    2: "env_2",
    3: "env_3",
    4: "lfo_1",
    5: "lfo_2",
    6: "lfo_3",
    7: "lfo_4",
    8: "macro_1",
    9: "macro_2",
    10: "macro_3",
    11: "macro_4",
    12: "velocity",
    13: "note",
    14: "mod_wheel",
    15: "pitch_wheel",
    16: "aftertouch",
    17: "random",
}
