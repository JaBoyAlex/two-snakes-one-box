#pragma once

// Command markers shared by the replay decoder and transform history.
constexpr unsigned TWIN_SNAKES_TRIAL_XFB_ADDRESS = 0x017fffe0;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_REGISTER = 0x21;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_BEGIN = 0x54534e01;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_END = 0x54534e02;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_CUT = 0x54534e03;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_SKIP_DRAW = 0x54534e04;
constexpr unsigned TWIN_SNAKES_PALETTE_PROBE_ALLOW_DRAW = 0x54534e05;
void SetTwinSnakesTrialOrdinaryDrawSkipped(bool skipped);
constexpr unsigned TWIN_SNAKES_POSE_SCENE_PREFIX = 0x6c000000;
constexpr unsigned TWIN_SNAKES_POSE_SCENE_MASK = 0xff000000;
constexpr unsigned TWIN_SNAKES_FRAME_AUDIT_PREFIX = 0x7a000000;
constexpr unsigned TWIN_SNAKES_FRAME_AUDIT_MASK = 0xff000000;
void SetTwinSnakesTrialPalettePhase(bool added);
void SetTwinSnakesTrialPoseScene(unsigned marker);
constexpr unsigned TWIN_SNAKES_OWNER_PROBE_REGISTER = 0x22;
constexpr unsigned TWIN_SNAKES_OWNER_PROBE_PREFIX = 0x9a000000;
constexpr unsigned TWIN_SNAKES_OWNER_PROBE_MASK = 0xfe000000;
constexpr unsigned TWIN_SNAKES_MODEL_METADATA_REGISTER = 0x23;
constexpr unsigned TWIN_SNAKES_MODEL_METADATA_COUNT_BITS = 9;
constexpr unsigned TWIN_SNAKES_MODEL_METADATA_COUNT_MASK = (1u << TWIN_SNAKES_MODEL_METADATA_COUNT_BITS) - 1;
constexpr unsigned TWIN_SNAKES_MODEL_METADATA_ASSET_MAX = 0x017ffdc0;
void TwinSnakesTrialSetBoundOwner(unsigned owner, unsigned metadata = 0);
unsigned TwinSnakesTrialPoseEpoch();
void TwinSnakesTrialClearPoseHistory(unsigned epoch);
void TwinSnakesTrialFinishPoseCommand();
