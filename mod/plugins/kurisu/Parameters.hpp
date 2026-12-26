// Every control port, in TTL order. This table is the single source: the plugin
// reads it, and tools/make_ttl.py writes the TTL files from it.
// Once anyone has the plugin on a pedalboard, never rename or remove a line.
#pragma once

enum Group { gAmp, gLead, gClean, gBoost, gComp, gChorus, gDelay, gReverb, gOutput, gSetup, kGroupCount, gNone = kGroupCount };
static const char* const kGroupName[kGroupCount]   = { "Amp", "Lead channel", "Clean channel", "Boost", "Comp", "Chorus", "Delay", "Reverb", "Output", "Setup" };
static const char* const kGroupSymbol[kGroupCount] = { "amp", "lead", "clean", "boost", "comp", "chorus", "delay", "reverb", "output", "setup" };

enum Kind { Knob, LogKnob, Toggle, Choice, Meter, Enabled };

struct ParamInfo { const char *symbol, *name; Group group; Kind kind; const char* unit; float min, max, def; const char* labels; };

#define KURISU_PARAMS(P) \
    P(Channel,      "channel",         "Channel",         gAmp,    Choice,  "",    0,    1,    0,    "Lead|Clean") \
    P(GateOn,       "gate_on",         "Gate On",         gAmp,    Toggle,  "",    0,    1,    1,    "") \
    P(Cab,          "cab",             "Cab IR",          gAmp,    Toggle,  "",    0,    1,    1,    "") \
    P(Master,       "master",          "Master",          gAmp,    Knob,    "",    0,    10,   5,    "") \
    P(LeadGain,     "lead_gain",       "Lead Gain",       gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadLow,      "lead_low",        "Lead Low",        gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadMid,      "lead_mid",        "Lead Mid",        gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadHigh,     "lead_high",       "Lead High",       gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadRes,      "lead_resonance",  "Lead Resonance",  gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadPres,     "lead_presence",   "Lead Presence",   gLead,   Knob,    "",    0,    10,   5,    "") \
    P(LeadGate,     "lead_gate",       "Lead Gate",       gLead,   Knob,    "%",   0,    100,  50,   "") \
    P(LeadTrim,     "lead_trim",       "Lead Input Trim", gLead,   Knob,    "dB",  -24,  24,   0,    "") \
    P(CleanGain,    "clean_gain",      "Clean Gain",      gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanLow,     "clean_low",       "Clean Low",       gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanMid,     "clean_mid",       "Clean Mid",       gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanHigh,    "clean_high",      "Clean High",      gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanRes,     "clean_resonance", "Clean Resonance", gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanPres,    "clean_presence",  "Clean Presence",  gClean,  Knob,    "",    0,    10,   5,    "") \
    P(CleanGate,    "clean_gate",      "Clean Gate",      gClean,  Knob,    "%",   0,    100,  50,   "") \
    P(CleanTrim,    "clean_trim",      "Clean Input Trim",gClean,  Knob,    "dB",  -24,  24,   0,    "") \
    P(BoostOn,      "boost_on",        "Boost On",        gBoost,  Toggle,  "",    0,    1,    0,    "") \
    P(BoostDrive,   "boost_drive",     "Boost Drive",     gBoost,  Knob,    "dB",  -12,  12,   0,    "") \
    P(BoostTone,    "boost_tone",      "Boost Tone",      gBoost,  Knob,    "",    0,    10,   5,    "") \
    P(BoostLevel,   "boost_level",     "Boost Level",     gBoost,  Knob,    "dB",  -12,  18,   9,    "") \
    P(CompOn,       "comp_on",         "Comp On",         gComp,   Toggle,  "",    0,    1,    0,    "") \
    P(CompThr,      "comp_threshold",  "Comp Threshold",  gComp,   Knob,    "dB",  -40,  0,    -18,  "") \
    P(CompRatio,    "comp_ratio",      "Comp Ratio",      gComp,   Knob,    "",    1,    20,   3,    "") \
    P(CompAttack,   "comp_attack",     "Comp Attack",     gComp,   LogKnob, "ms",  0.1,  300,  10,   "") \
    P(CompRelease,  "comp_release",    "Comp Release",    gComp,   LogKnob, "ms",  10,   1000, 120,  "") \
    P(CompMakeup,   "comp_makeup",     "Comp Level",      gComp,   Knob,    "dB",  0,    24,   0,    "") \
    P(ChorusOn,     "chorus_on",       "Chorus On",       gChorus, Toggle,  "",    0,    1,    0,    "") \
    P(ChorusRate,   "chorus_rate",     "Chorus Rate",     gChorus, LogKnob, "Hz",  0.1,  8,    0.6,  "") \
    P(ChorusDepth,  "chorus_depth",    "Chorus Depth",    gChorus, Knob,    "",    0,    1,    0.25, "") \
    P(ChorusMix,    "chorus_mix",      "Chorus Mix",      gChorus, Knob,    "",    0,    1,    0.3,  "") \
    P(DelayOn,      "delay_on",        "Delay On",        gDelay,  Toggle,  "",    0,    1,    0,    "") \
    P(DelayTime,    "delay_time",      "Delay Time",      gDelay,  Knob,    "ms",  1,    2000, 375,  "") \
    P(DelayFb,      "delay_feedback",  "Delay Feedback",  gDelay,  Knob,    "",    0,    0.9,  0.3,  "") \
    P(DelayMix,     "delay_mix",       "Delay Mix",       gDelay,  Knob,    "",    0,    1,    0.25, "") \
    P(DelaySync,    "delay_sync",      "Delay Sync",      gDelay,  Toggle,  "",    0,    1,    0,    "") \
    P(DelayDiv,     "delay_division",  "Delay Division",  gDelay,  Choice,  "",    0,    4,    0,    "1/4|1/8|1/8.|1/16|1/2") \
    P(ReverbOn,     "reverb_on",       "Reverb On",       gReverb, Toggle,  "",    0,    1,    0,    "") \
    P(ReverbLevel,  "reverb_level",    "Reverb Level",    gReverb, Knob,    "%",   0,    100,  35,   "") \
    P(ReverbDecay,  "reverb_decay",    "Reverb Decay",    gReverb, Knob,    "",    0,    10,   10,   "") \
    P(ReverbTone,   "reverb_tone",     "Reverb Tone",     gReverb, Knob,    "",    0,    10,   10,   "") \
    P(ReverbPre,    "reverb_predelay", "Reverb Pre-delay",gReverb, Knob,    "ms",  0,    100,  0,    "") \
    P(Stereo,       "stereo",          "Output Mode",     gOutput, Choice,  "",    0,    1,    0,    "Mono|Stereo") \
    P(DoublerOn,    "doubler_on",      "Doubler On",      gOutput, Toggle,  "",    0,    1,    0,    "") \
    P(DoublerTime,  "doubler_time",    "Doubler Time",    gOutput, Knob,    "ms",  0,    40,   7,    "") \
    P(Skin,         "skin",            "Skin",            gSetup,  Choice,  "",    0,    2,    0,    "Stealth Blackout|Seigaiha Indigo|Classic") \
    P(InLevel,      "in_level",        "Input Level",     gNone,   Meter,   "dB",  -60,  12,   -60,  "") \
    P(Bypass,       "lv2_enabled",     "Enabled",         gNone,   Enabled, "",    0,    1,    0,    "")

enum Param {
#define P(id, symbol, name, group, kind, unit, min, max, def, labels) k##id,
    KURISU_PARAMS(P)
#undef P
    kParameterCount
};

static const ParamInfo kParams[kParameterCount] = {
#define P(id, symbol, name, group, kind, unit, min, max, def, labels) { symbol, name, group, kind, unit, min, max, def, labels },
    KURISU_PARAMS(P)
#undef P
};
