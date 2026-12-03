"""Switch between the stock shared and split viewports for local co-op cameras."""

from struct import pack, unpack

from build_toybox_test import EVENT_BUS, GAME_PLAYERS, GET_IMAGE_BASE, PRIMARY_PLAYER, WORLD_PROPERTY_BOOL, ZONE_MANAGER, rva
from coop_arenas_discs import ARENA_DISC_STATE_SIZE, FIND_ACTOR_COMPONENT, IS_TRANSITION, WORLD_PROPERTY_INTEGER
from coop_collection_native import PEER

CAMERA_TICK = 0x3F80
GET_AVATAR_POSITION = 0x4320
RECORD_CAMERA = 0x4380
FORGET_CAMERA = 0x43F0
BIND_SHARED_VIEW = 0x4470
SIDE_FOCAL_POINT = 0x45C0
SHARED_TARGET_TRANSFORM = 0x4620
WRITE_SHARED_FOCUS = 0x4680
FOLLOW_SHARED_CAMERA = 0x46D0
RECORD_DUNGEON_CAMERA = 0x47A0
FORGET_DUNGEON_CAMERA = 0x4800
SELECT_DUNGEON_CAMERA = 0x4840
SELECT_HUB_CAMERA = 0x4910
SHARED_INVITE_VIEWPORT = 0x4A60

SHARED_SCREEN_OWNER = ARENA_DISC_STATE_SIZE
PLAYER_CAMERA_RIGS = SHARED_SCREEN_OWNER + 4
PLAYER_CAMERA_PRESETS = PLAYER_CAMERA_RIGS + 4 * 4
SHARED_CAMERA_RIG = PLAYER_CAMERA_PRESETS + 4 * 4
SHARED_CAMERA_VIEW = SHARED_CAMERA_RIG + 4
SHARED_CAMERA_PUSHED = SHARED_CAMERA_VIEW + 4
SHARED_CAMERA_FOCUS = SHARED_CAMERA_PUSHED + 4
SHARED_CAMERA_TARGET = SHARED_CAMERA_FOCUS + 3 * 4
SHARED_TOP_DOWN_EYE = SHARED_CAMERA_TARGET + 4
DUNGEON_CAMERA_RIGS = SHARED_TOP_DOWN_EYE + 4
DUNGEON_CAMERA_COMPONENTS = DUNGEON_CAMERA_RIGS + 4 * 4
SHARED_HUB_ZONE = DUNGEON_CAMERA_COMPONENTS + 4 * 4
CAMERA_STATE_SIZE = SHARED_HUB_ZONE + 4

PUSH_CAMERA = 0x12EE310
POP_CAMERA = 0x12EA100
SIMPLE_CAMERA_COUNTS = 0x1A601C4
GET_AVATAR_ENTITY = 0x783CE0
TRANSFORM_COMPONENT_ID = 0x1AB7308
AVATAR_CAMERA_COMPONENT_ID = 0x1AB5370
GET_WORLD_POSITION = 0x142C530
ACTIVE_VIEWPORT_COUNT = 0x1AB75B0
VIEWPORTS = 0x1AB75B4
CAMERA_MANAGER = 0x1AB7710
GET_CAMERA_RIG = 0x1469A40
PUSH_VIEWPORT_CAMERA = 0x14712C0
POP_VIEWPORT_CAMERA = 0x14712D0
GET_FOCAL_POINT = 0x146C390
GET_TARGET_TRANSFORM = 0x1313E90
INVERT_CAMERA_TRANSFORM = 0x40F7F0
PLAYER_VIEWPORT = 0x109A400
CAMERA_TARGET = 0x78
FIXED_POSITION_CAMERA_VTABLE = 0x17288EC
FIXED_CAMERA_EYE = 0x838
ADD_SHARED_SCREEN_REQUEST = 0x10B9200
REMOVE_SHARED_SCREEN_REQUEST = 0x10B9250
SHARED_CAMERA_NAME = 0x16FFF3C
STRING_INIT = 0x416D50
STRING_RELEASE = 0x416C70
PLAYSET_UNIQUE_ID = 0x17009A4
IS_DUNGEON_HUB = 0x166ABF0

MERGE_DISTANCE = 12.0
SPLIT_DISTANCE = 18.0
# SimpleCamera presets in rumpustoy.lua.
TOP_DOWN_PRESET = 1
DUNGEON_PRESET = 4
# PlaysetUniqueID values in gamedb/core/zonelist.lua.
KYLN_PLAYSET_ID = 7
BRAVE_PLAYSET_ID = 9

CAMERA_CALLS = (
    (0xDFAC9F, PUSH_CAMERA, RECORD_CAMERA),
    (0xDCF1CF, POP_CAMERA, FORGET_CAMERA),
    (0xDE899B, PUSH_CAMERA, RECORD_DUNGEON_CAMERA),
    (0xDE8A91, POP_CAMERA, FORGET_DUNGEON_CAMERA),
    (0x130B81D, GET_FOCAL_POINT, SIDE_FOCAL_POINT),
    (0x1469D3C, GET_TARGET_TRANSFORM, SHARED_TARGET_TRANSFORM),
    (0x1471C16, INVERT_CAMERA_TRANSFORM, FOLLOW_SHARED_CAMERA),
    (0xB32318, PLAYER_VIEWPORT, SHARED_INVITE_VIEWPORT),
    (0xB4AF0E, PLAYER_VIEWPORT, SHARED_INVITE_VIEWPORT),
    (0xB64195, PLAYER_VIEWPORT, SHARED_INVITE_VIEWPORT),
    (0xDFEA55, PLAYER_VIEWPORT, SHARED_INVITE_VIEWPORT),
)


def camera_hooks(code_rva, state_rva):
    from coop_guest_join import PROXY_JOIN_PLAYERS

    owner = state_rva + SHARED_SCREEN_OWNER
    player_rigs = state_rva + PLAYER_CAMERA_RIGS
    player_presets = state_rva + PLAYER_CAMERA_PRESETS
    shared_rig = state_rva + SHARED_CAMERA_RIG
    shared_view = state_rva + SHARED_CAMERA_VIEW
    shared_pushed = state_rva + SHARED_CAMERA_PUSHED
    focus = state_rva + SHARED_CAMERA_FOCUS
    shared_target = state_rva + SHARED_CAMERA_TARGET
    top_down_eye = state_rva + SHARED_TOP_DOWN_EYE
    dungeon_rigs = state_rva + DUNGEON_CAMERA_RIGS
    dungeon_components = state_rva + DUNGEON_CAMERA_COMPONENTS
    hub_zone = state_rva + SHARED_HUB_ZONE
    active_counts = rva(SIMPLE_CAMERA_COUNTS)
    get_base = code_rva + GET_IMAGE_BASE
    merge_squared = unpack("<I", pack("<f", MERGE_DISTANCE ** 2))[0]
    split_squared = unpack("<I", pack("<f", SPLIT_DISTANCE ** 2))[0]

    # Use the engine's shared-screen request list so it can save and restore
    # both viewport bindings. Only remove the request created by this mod.
    tick = f"""
        push esi
        push edi
        push ebp
        sub esp, 0x2c
        mov esi, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        cmp esi, dword ptr [ebx + {owner}]
        je check_ready
        mov dword ptr [ebx + {owner}], 0
        mov dword ptr [ebx + {shared_rig}], 0
        mov dword ptr [ebx + {shared_view}], 0
        mov dword ptr [ebx + {shared_pushed}], 0
        mov dword ptr [ebx + {shared_target}], 0
        mov dword ptr [ebx + {top_down_eye}], 0
        mov dword ptr [ebx + {hub_zone}], 0
    check_ready:
        test esi, esi
        jz camera_done
        cmp dword ptr [ebx + {rva(EVENT_BUS)}], 0
        je camera_done
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        test ecx, ecx
        jz release_shared
        cmp dword ptr [ecx + 0x168], 0
        je release_shared
        cmp dword ptr [esi + 0xc4], 0
        jne get_actors
        xor eax, eax
        call {code_rva + BIND_SHARED_VIEW}
        mov dword ptr [ebx + {owner}], 0
    get_actors:
        call {code_rva + PEER}
        cmp eax, 4
        jae release_shared
        cmp esi, dword ptr [ebx + {state_rva + PROXY_JOIN_PLAYERS}]
        je release_shared
        mov dword ptr [esp + 0x20], eax
        imul eax, eax, 0x48
        mov edx, dword ptr [esi + 0xe8]
        mov ebp, dword ptr [edx + eax + 0x40]
        test ebp, ebp
        jz release_shared
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae release_shared
        mov dword ptr [esp + 0x24], eax
        imul eax, eax, 0x48
        mov edx, dword ptr [esi + 0xe8]
        mov edi, dword ptr [edx + eax + 0x40]
        test edi, edi
        jz release_shared

        call {code_rva + SELECT_HUB_CAMERA}
        cmp eax, -1
        je release_shared
        test eax, eax
        jnz use_dungeon_camera
        mov eax, dword ptr [esp + 0x24]
        mov ecx, dword ptr [esp + 0x20]
        call {code_rva + SELECT_DUNGEON_CAMERA}
        cmp eax, -1
        je release_shared
        test eax, eax
        je simple_camera
    use_dungeon_camera:
        mov dword ptr [esp + 0x1c], {DUNGEON_PRESET}
        mov dword ptr [esp + 0x28], eax
        jmp check_world
    simple_camera:
        mov eax, dword ptr [esp + 0x24]
        call refresh_camera
        mov eax, dword ptr [esp + 0x20]
        call refresh_camera
        mov ecx, dword ptr [esp + 0x24]
        mov edx, dword ptr [ebx + ecx*4 + {player_presets}]
        cmp edx, dword ptr [ebx + eax*4 + {player_presets}]
        jne release_shared
        lea eax, [edx - {TOP_DOWN_PRESET}]
        cmp eax, {DUNGEON_PRESET - TOP_DOWN_PRESET}
        ja release_shared
        mov dword ptr [esp + 0x1c], edx
        mov edx, dword ptr [ebx + ecx*4 + {player_rigs}]
        mov dword ptr [esp + 0x28], edx
    check_world:
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        mov eax, dword ptr [ecx + 0x168]
        lea edx, [ebx + {rva(IS_TRANSITION)}]
        push 0
        push 0
        push eax
        push edx
        call {rva(WORLD_PROPERTY_BOOL)}
        test al, al
        jnz release_shared
        cmp dword ptr [esp + 0x1c], {DUNGEON_PRESET}
        jne read_positions
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        push 0
        push 0
        push dword ptr [ecx + 0x168]
        lea eax, [ebx + {rva(PLAYSET_UNIQUE_ID)}]
        push eax
        call {rva(WORLD_PROPERTY_INTEGER)}
        cmp eax, {KYLN_PLAYSET_ID}
        je read_positions
        cmp eax, {BRAVE_PLAYSET_ID}
        jne release_shared
    read_positions:
        mov eax, edi
        lea edx, [esp + 4]
        call {code_rva + GET_AVATAR_POSITION}
        test eax, eax
        jz release_shared
        mov eax, ebp
        lea edx, [esp + 0x10]
        call {code_rva + GET_AVATAR_POSITION}
        test eax, eax
        jz release_shared

        movss xmm0, dword ptr [esp + 4]
        subss xmm0, dword ptr [esp + 0x10]
        mulss xmm0, xmm0
        movss xmm1, dword ptr [esp + 8]
        subss xmm1, dword ptr [esp + 0x14]
        mulss xmm1, xmm1
        addss xmm0, xmm1
        movss xmm1, dword ptr [esp + 0xc]
        subss xmm1, dword ptr [esp + 0x18]
        mulss xmm1, xmm1
        addss xmm0, xmm1
        cmp dword ptr [ebx + {owner}], 0
        je try_merge
        mov eax, {split_squared}
        movd xmm1, eax
        ucomiss xmm0, xmm1
        jp release_shared
        jb update_shared_view
        jmp release_shared
    try_merge:
        mov eax, {merge_squared}
        movd xmm1, eax
        ucomiss xmm0, xmm1
        jp camera_done
        ja camera_done
        cmp dword ptr [esi + 0xc4], 0
        jne camera_done
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 2
        jne camera_done
        call request_name
        mov dword ptr [ebx + {owner}], esi
        lea eax, [esp]
        push 0
        push eax
        mov ecx, esi
        call {rva(ADD_SHARED_SCREEN_REQUEST)}
        lea ecx, [esp]
        call {rva(STRING_RELEASE)}
    update_shared_view:
        mov edx, 0x3f000000
        movd xmm2, edx
        movss xmm0, dword ptr [esp + 4]
        addss xmm0, dword ptr [esp + 0x10]
        mulss xmm0, xmm2
        movss dword ptr [ebx + {focus}], xmm0
        movss xmm0, dword ptr [esp + 8]
        addss xmm0, dword ptr [esp + 0x14]
        mulss xmm0, xmm2
        movss dword ptr [ebx + {focus + 4}], xmm0
        movss xmm0, dword ptr [esp + 0xc]
        addss xmm0, dword ptr [esp + 0x18]
        mulss xmm0, xmm2
        movss dword ptr [ebx + {focus + 8}], xmm0
        mov eax, dword ptr [esp + 0x28]
        mov edx, dword ptr [esp + 0x1c]
        call {code_rva + BIND_SHARED_VIEW}
        jmp camera_done
    release_shared:
        cmp dword ptr [ebx + {owner}], 0
        je camera_done
        xor eax, eax
        call {code_rva + BIND_SHARED_VIEW}
        call request_name
        mov dword ptr [ebx + {owner}], 0
        lea eax, [esp]
        push eax
        mov ecx, esi
        call {rva(REMOVE_SHARED_SCREEN_REQUEST)}
    finish_request:
        lea ecx, [esp]
        call {rva(STRING_RELEASE)}
    camera_done:
        add esp, 0x2c
        pop ebp
        pop edi
        pop esi
        ret
    request_name:
        lea ecx, [esp + 4]
        lea eax, [ebx + {rva(SHARED_CAMERA_NAME)}]
        push eax
        call {rva(STRING_INIT)}
        ret
    refresh_camera:
        cmp dword ptr [ebx + eax*4 + {active_counts}], 0
        jg camera_refreshed
        mov dword ptr [ebx + eax*4 + {player_rigs}], 0
        mov dword ptr [ebx + eax*4 + {player_presets}], 0
    camera_refreshed:
        ret
    """

    # Resolve the actor and its transform just as the stock shared camera
    # does. The caller supplies a 3-float destination in EDX.
    position = f"""
        push edx
        push eax
        call {rva(GET_AVATAR_ENTITY)}
        add esp, 4
        test eax, eax
        jz no_position
        movzx ecx, word ptr [ebx + {rva(TRANSFORM_COMPONENT_ID)}]
        push ecx
        push dword ptr [eax + 4]
        call {rva(FIND_ACTOR_COMPONENT)}
        add esp, 8
        test eax, eax
        jz no_position
        mov ecx, eax
        call {rva(GET_WORLD_POSITION)}
        ret
    no_position:
        pop edx
        ret
    """
    # These call sites provide ESI = SimpleCamera and EDI = player slot.
    record = f"""
        push ebx
        call {get_base}
        mov eax, dword ptr [esp + 8]
        mov dword ptr [ebx + edi*4 + {player_rigs}], eax
        test eax, eax
        jz store_preset
        mov eax, dword ptr [esi + 0x94]
    store_preset:
        mov dword ptr [ebx + edi*4 + {player_presets}], eax
        pop ebx
        jmp {rva(PUSH_CAMERA)}
    """

    forget = f"""
        push ebx
        call {get_base}
        mov eax, dword ptr [esp + 8]
        cmp dword ptr [ebx + edi*4 + {player_rigs}], eax
        jne stock_pop
        mov dword ptr [ebx + edi*4 + {player_rigs}], 0
        mov dword ptr [ebx + edi*4 + {player_presets}], 0
    stock_pop:
        pop ebx
        jmp {rva(POP_CAMERA)}
    """
    # Take the toy's existing camera rig to the surviving viewport. The
    # shared-screen switch detaches both per-player camera components.
    bind_shared_view = f"""
        push ebp
        push esi
        push edi
        mov esi, eax
        mov ebp, edx
        xor edi, edi
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 0
        je shared_view_changed
        mov eax, dword ptr [ebx + {rva(VIEWPORTS)}]
        test eax, eax
        jz shared_view_changed
        mov edi, dword ptr [eax + 0xc]
        cmp edi, dword ptr [ebx + {shared_view}]
        jne shared_view_changed
        cmp esi, dword ptr [ebx + {shared_rig}]
        je shared_view_done
    shared_view_changed:
        mov eax, dword ptr [ebx + {shared_rig}]
        mov dword ptr [ebx + {shared_rig}], 0
        mov dword ptr [ebx + {shared_target}], 0
        mov dword ptr [ebx + {top_down_eye}], 0
        cmp edi, dword ptr [ebx + {shared_view}]
        jne shared_view_unbound
        cmp dword ptr [ebx + {shared_pushed}], 0
        je shared_view_unbound
        push eax
        mov ecx, edi
        call {rva(POP_VIEWPORT_CAMERA)}
    shared_view_unbound:
        mov dword ptr [ebx + {shared_view}], 0
        mov dword ptr [ebx + {shared_pushed}], 0
        test esi, esi
        jz shared_view_done
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 1
        jne shared_view_done
        test edi, edi
        jz shared_view_done
        mov ecx, dword ptr [ebx + {rva(CAMERA_MANAGER)}]
        test ecx, ecx
        jz shared_view_done
        push esi
        call {rva(GET_CAMERA_RIG)}
        test eax, eax
        jz shared_view_done
        mov ecx, dword ptr [edi + 0x160]
        test ecx, ecx
        jz shared_view_done
        cmp ebp, {TOP_DOWN_PRESET}
        jne bind_target
        lea edx, [ebx + {rva(FIXED_POSITION_CAMERA_VTABLE)}]
        cmp dword ptr [eax], edx
        jne bind_target
        lea edx, [eax + {FIXED_CAMERA_EYE}]
        mov dword ptr [ebx + {top_down_eye}], edx
    bind_target:
        lea edx, [eax + {CAMERA_TARGET}]
        mov dword ptr [ebx + {shared_target}], edx
        mov dword ptr [ebx + {shared_view}], edi
        mov dword ptr [ebx + {shared_rig}], esi
        mov eax, dword ptr [ecx + 0x14]
    find_shared_rig:
        test eax, eax
        jz push_shared_rig
        cmp dword ptr [eax + 0xc], esi
        je shared_view_done
        mov eax, dword ptr [eax]
        jmp find_shared_rig
    push_shared_rig:
        push 15
        push esi
        mov ecx, edi
        call {rva(PUSH_VIEWPORT_CAMERA)}
        movzx eax, al
        mov dword ptr [ebx + {shared_pushed}], eax
        test eax, eax
        jnz shared_view_done
        mov dword ptr [ebx + {shared_rig}], 0
        mov dword ptr [ebx + {shared_target}], 0
        mov dword ptr [ebx + {top_down_eye}], 0
    shared_view_done:
        pop edi
        pop esi
        pop ebp
        ret
    """

    # Keep the native direction, distance and projection. Feed the side-view
    # framing callback the pair's midpoint in place of its single actor.
    side_focus_hook = f"""
        push ebx
        call {get_base}
        push dword ptr [esp + 0x10]
        push dword ptr [esp + 0x10]
        push dword ptr [esp + 0x10]
        call {rva(GET_FOCAL_POINT)}
        add esp, 0xc
        cmp dword ptr [ebx + {shared_rig}], 0
        je side_focus_done
        mov edx, dword ptr [ebx + {shared_view}]
        cmp edx, dword ptr [esp + 0xc]
        jne side_focus_done
        call {code_rva + WRITE_SHARED_FOCUS}
    side_focus_done:
        pop ebx
        ret
    """

    # Fixed top-down cameras have a separate eye transform. Pan it with
    # the pair on the ground plane while retaining its configured height.
    shared_target_hook = f"""
        push ebx
        push esi
        call {get_base}
        mov esi, ecx
        push dword ptr [esp + 0x10]
        push dword ptr [esp + 0x10]
        call {rva(GET_TARGET_TRANSFORM)}
        cmp esi, dword ptr [ebx + {shared_target}]
        jne check_top_down_eye
        call {code_rva + WRITE_SHARED_FOCUS}
        jmp shared_target_done
    check_top_down_eye:
        cmp esi, dword ptr [ebx + {top_down_eye}]
        jne shared_target_done
        mov edx, dword ptr [ebx + {focus}]
        mov dword ptr [eax + 0x10], edx
        mov edx, dword ptr [ebx + {focus + 8}]
        mov dword ptr [eax + 0x18], edx
    shared_target_done:
        pop esi
        pop ebx
        ret 8
    """

    write_focus = f"""
        mov edx, dword ptr [ebx + {focus}]
        mov dword ptr [eax + 0x10], edx
        movss xmm0, dword ptr [ebx + {focus + 4}]
        mov edx, 0x3fc00000
        movd xmm1, edx
        addss xmm0, xmm1
        movss dword ptr [eax + 0x14], xmm0
        mov edx, dword ptr [ebx + {focus + 8}]
        mov dword ptr [eax + 0x18], edx
        ret
    """

    # Apply the midpoint to the rendered camera transform, after the rig's
    # fixed-position and smoothing logic. Preserve its orientation and the
    # signed distance from the native aim point along the viewing axis.
    # ESI is the evaluating camera, whose scene is at +0x14. ECX is its
    # world transform at this call site.
    follow_shared_camera = f"""
        push ebx
        call {get_base}
        mov eax, dword ptr [esi + 0x14]
        cmp eax, dword ptr [ebx + {shared_view}]
        jne invert_transform
        cmp dword ptr [ebx + {shared_rig}], 0
        je invert_transform
        movss xmm0, dword ptr [ecx + 0x30]
        subss xmm0, dword ptr [esi + 0x48]
        mulss xmm0, dword ptr [ecx + 0x20]
        movss xmm1, dword ptr [ecx + 0x34]
        subss xmm1, dword ptr [esi + 0x4c]
        mulss xmm1, dword ptr [ecx + 0x24]
        addss xmm0, xmm1
        movss xmm1, dword ptr [ecx + 0x38]
        subss xmm1, dword ptr [esi + 0x50]
        mulss xmm1, dword ptr [ecx + 0x28]
        addss xmm0, xmm1
        movd eax, xmm0
        and eax, 0x7fffffff
        cmp eax, 0x3f800000
        jb invert_transform
        cmp eax, 0x7f800000
        jae invert_transform
        movss xmm1, dword ptr [ecx + 0x20]
        mulss xmm1, xmm0
        addss xmm1, dword ptr [ebx + {focus}]
        movss dword ptr [ecx + 0x30], xmm1
        movss xmm1, dword ptr [ecx + 0x24]
        mulss xmm1, xmm0
        mov eax, 0x3fc00000
        movd xmm2, eax
        addss xmm1, xmm2
        addss xmm1, dword ptr [ebx + {focus + 4}]
        movss dword ptr [ecx + 0x34], xmm1
        mulss xmm0, dword ptr [ecx + 0x28]
        addss xmm0, dword ptr [ebx + {focus + 8}]
        movss dword ptr [ecx + 0x38], xmm0
    invert_transform:
        pop ebx
        jmp {rva(INVERT_CAMERA_TRANSFORM)}
    """

    # DungeonCrawlCamera keeps its own per-player rigs. Its activation and
    # teardown also pass the local player's slot in EDI.
    record_dungeon = f"""
        push ebx
        call {get_base}
        cmp edi, 4
        jae dungeon_push
        mov dword ptr [ebx + edi*4 + {dungeon_components}], ecx
        mov eax, dword ptr [esp + 8]
        mov dword ptr [ebx + edi*4 + {dungeon_rigs}], eax
    dungeon_push:
        pop ebx
        jmp {rva(PUSH_CAMERA)}
    """

    forget_dungeon = f"""
        push ebx
        call {get_base}
        cmp edi, 4
        jae dungeon_pop
        cmp dword ptr [ebx + edi*4 + {dungeon_components}], ecx
        jne dungeon_pop
        mov eax, dword ptr [esp + 8]
        cmp dword ptr [ebx + edi*4 + {dungeon_rigs}], eax
        jne dungeon_pop
        mov dword ptr [ebx + edi*4 + {dungeon_rigs}], 0
        mov dword ptr [ebx + edi*4 + {dungeon_components}], 0
    dungeon_pop:
        pop ebx
        jmp {rva(POP_CAMERA)}
    """

    # Return the main player's rig, zero if neither player has a current
    # dungeon camera, or -1 if just one has it and the view must stay split.
    # Compare against live avatar components so a rig can persist across
    # rooms while an old avatar's rig cannot be reused by its replacement.
    select_dungeon = f"""
        push ecx
        mov edx, edi
        call live_dungeon_rig
        pop ecx
        push eax
        mov eax, ecx
        mov edx, ebp
        call live_dungeon_rig
        pop edx
        test eax, eax
        jz only_primary
        test edx, edx
        jz one_dungeon_camera
        mov eax, edx
        ret
    only_primary:
        test edx, edx
        jz dungeon_selection_done
    one_dungeon_camera:
        mov eax, -1
    dungeon_selection_done:
        ret
    live_dungeon_rig:
        cmp dword ptr [ebx + eax*4 + {dungeon_rigs}], 0
        je no_live_rig
        push eax
        movzx ecx, word ptr [ebx + {rva(AVATAR_CAMERA_COMPONENT_ID)}]
        push ecx
        push edx
        call {rva(FIND_ACTOR_COMPONENT)}
        add esp, 8
        pop ecx
        cmp eax, dword ptr [ebx + ecx*4 + {dungeon_components}]
        jne no_live_rig
        mov eax, dword ptr [ebx + ecx*4 + {dungeon_rigs}]
        ret
    no_live_rig:
        xor eax, eax
        ret
    """

    # A level-selection hub can install its camera through the scene rather
    # than through the players' DungeonCrawlCamera components. Sample both
    # current viewport rigs before merging and retain the chosen rig until
    # the players separate or leave the hub.
    select_hub = f"""
        push ebp
        push esi
        push edi
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        mov esi, dword ptr [ecx + 0x168]
        push 0
        push 0
        push esi
        lea eax, [ebx + {rva(IS_DUNGEON_HUB)}]
        push eax
        call {rva(WORLD_PROPERTY_BOOL)}
        test al, al
        jz no_hub_camera
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        push 0
        push 0
        push esi
        lea eax, [ebx + {rva(PLAYSET_UNIQUE_ID)}]
        push eax
        call {rva(WORLD_PROPERTY_INTEGER)}
        cmp eax, {KYLN_PLAYSET_ID}
        je check_hub_viewports
        cmp eax, {BRAVE_PLAYSET_ID}
        jne no_hub_camera
    check_hub_viewports:
        mov eax, dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}]
        cmp eax, 1
        jne check_split_hub
        cmp esi, dword ptr [ebx + {hub_zone}]
        jne hub_stays_split
        mov eax, dword ptr [ebx + {shared_rig}]
        test eax, eax
        jnz hub_selection_done
        jmp hub_stays_split
    check_split_hub:
        cmp eax, 2
        jne hub_stays_split
        mov eax, dword ptr [ebx + {rva(VIEWPORTS)}]
        test eax, eax
        jz hub_stays_split
        mov edi, eax
        mov eax, dword ptr [edi + 0xc]
        call hub_viewport_rig
        test eax, eax
        jz hub_stays_split
        mov ebp, eax
        mov eax, dword ptr [edi + 0x1c]
        call hub_viewport_rig
        test eax, eax
        jz hub_stays_split
        mov ecx, dword ptr [ebx + {rva(CAMERA_MANAGER)}]
        test ecx, ecx
        jz hub_stays_split
        push eax
        call {rva(GET_CAMERA_RIG)}
        test eax, eax
        jz hub_stays_split
        mov edi, dword ptr [eax]
        mov ecx, dword ptr [ebx + {rva(CAMERA_MANAGER)}]
        push ebp
        call {rva(GET_CAMERA_RIG)}
        test eax, eax
        jz hub_stays_split
        cmp edi, dword ptr [eax]
        jne hub_stays_split
        mov dword ptr [ebx + {hub_zone}], esi
        mov eax, ebp
        jmp hub_selection_done
    no_hub_camera:
        mov dword ptr [ebx + {hub_zone}], 0
        xor eax, eax
        jmp hub_selection_done
    hub_stays_split:
        mov eax, -1
    hub_selection_done:
        pop edi
        pop esi
        pop ebp
        ret
    hub_viewport_rig:
        test eax, eax
        jz no_hub_rig
        mov eax, dword ptr [eax + 0x160]
        test eax, eax
        jz no_hub_rig
        mov eax, dword ptr [eax + 0x14]
        test eax, eax
        jz no_hub_rig
        cmp dword ptr [eax + 8], 15
        ja no_hub_rig
        mov eax, dword ptr [eax + 0xc]
        ret
    no_hub_rig:
        xor eax, eax
        ret
    """

    # ChallengeInfo and the lobby screens take separate player and viewport
    # arguments. Use the live viewport for display and keep the player slot
    # for the recipient's input and reply.
    invite_viewport = f"""
        push ebx
        call {get_base}
        cmp ecx, dword ptr [ebx + {owner}]
        jne stock_invite_viewport
        cmp dword ptr [ebx + {shared_rig}], 0
        je stock_invite_viewport
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 1
        jne stock_invite_viewport
        mov eax, dword ptr [esp + 8]
        cmp eax, 4
        jae stock_invite_viewport
        imul eax, eax, 0x48
        mov edx, dword ptr [ecx + 0xe8]
        cmp dword ptr [edx + eax + 0xc], 1
        jne stock_invite_viewport
        pop ebx
        xor eax, eax
        ret 8
    stock_invite_viewport:
        pop ebx
        jmp {rva(PLAYER_VIEWPORT)}
    """

    return (
        (CAMERA_TICK, tick), (GET_AVATAR_POSITION, position),
        (RECORD_CAMERA, record), (FORGET_CAMERA, forget),
        (BIND_SHARED_VIEW, bind_shared_view), (SIDE_FOCAL_POINT, side_focus_hook),
        (SHARED_TARGET_TRANSFORM, shared_target_hook), (WRITE_SHARED_FOCUS, write_focus),
        (FOLLOW_SHARED_CAMERA, follow_shared_camera),
        (RECORD_DUNGEON_CAMERA, record_dungeon), (FORGET_DUNGEON_CAMERA, forget_dungeon),
        (SELECT_DUNGEON_CAMERA, select_dungeon),
        (SELECT_HUB_CAMERA, select_hub),
        (SHARED_INVITE_VIEWPORT, invite_viewport),
    )
