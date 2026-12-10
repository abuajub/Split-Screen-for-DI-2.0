"""Use the native missing-figure flow and remember the guest's figure for the session."""

from build_toybox_test import (
    CHECK_WORLD, FRONTEND_LAYER, GAME_PLAYERS, GET_IMAGE_BASE, GET_TICK_COUNT_IAT, IS_FRONTEND_WORLD,
    PREPARE_FIGURE, PRIMARY_PLAYER, rva,
)
from coop_camera import ACTIVE_VIEWPORT_COUNT, CAMERA_STATE_SIZE
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER, READER_SKU
from coop_menu_input import (
    PAUSE_IN_BACKGROUND, READ_COLLECTION_NAVIGATION, READ_COLLECTION_TAB_BUTTONS, READ_MENU_BUMPERS,
    RESUME_IN_BACKGROUND, USE_MOUSE_TOOL_WHEEL,
)
from coop_player_slot import FIND_JOIN_PAD, LUA_PUSH_INTEGER, PAD_ID, SLOT_FOR_DEVICE, UNBIND_SLOT
from coop_single_pad import HANDOFF_DRIVER


PROXY_JOIN_PLAYERS = CAMERA_STATE_SIZE
SELECTED_FIGURE = PROXY_JOIN_PLAYERS + 4
BACKGROUND_PAUSE_DEPTH = SELECTED_FIGURE + 4
SAVED_GUEST_PAD = BACKGROUND_PAUSE_DEPTH + 4
NEXT_REJOIN = SAVED_GUEST_PAD + 4
WORLD_REJECTED_FIGURE = NEXT_REJOIN + 4
JOIN_REQUEST_PENDING = WORLD_REJECTED_FIGURE + 4
QUEUED_GUEST_PAD = JOIN_REQUEST_PENDING + 4
QUEUED_GUEST_PLAYERS = QUEUED_GUEST_PAD + 4
QUEUED_GUEST_ZONE = QUEUED_GUEST_PLAYERS + 4
GUEST_JOIN_STATE_SIZE = QUEUED_GUEST_ZONE + 4

BEGIN_GUEST_JOIN = 0x5000
JOIN_AVATAR = 0x5100
READER_JOIN_COMMAND = 0x51C0
RESUME_GUEST_JOIN = 0x6340
REMEMBER_GUEST_JOIN = 0x6440
CLEAR_GUEST_JOIN_ATTEMPT = 0x6470
FORGET_GUEST_ON_REMOVE = 0x64A0
FORGET_GUEST_ON_GATEWAY_EXIT = 0x6500
FORGET_GUEST_FOR_SLOT = 0x6550
CLEAR_GUEST_REJOIN = 0x6580
DROP_GUEST_ON_MENU_EXIT = 0x6640
GUEST_FIGURE_WARNING = 0x6680
IS_GUEST_SPAWNING = 0x76C0

PICK_AVATAR = 0xABA9E0
PICK_JOIN_AVATAR_RETURN = 0xAB6EE3
PROXY_AVATAR = 0x165D788
STRING_INIT = 0x416D50
MISMATCHED_TOYS_P2 = 0x16A1180
PLAYER_PAUSED = 0x1A87608
AVATAR_READER = 0x19A293C
IS_FIGURE_VALID = 0xDAEF80
FIGURE_WRONG_PLAYSET = 1
FIGURE_CROSSOVER_LOCKED = 3
FIGURE_WORLD_SKU_ONLY = 7
READER_RULES = 0x1A89B4C
USE_READER_RULES = 0x10CDF70
REMOVE_PLAYER = 0xB2DCA0
REMOVE_PLAYER_VFUNC = 0xC4
PAUSE_EXIT_GAME = 0xB3CE20
GET_GATEWAY_PLAYER = 0x4896F0
REJOIN_RETRY_MS = 1500
IS_SPAWN_CHOREOGRAPHY_PLAYING = 0xAA0AF0

GUEST_JOIN_POINTERS = (
    (0x165D290, PICK_AVATAR, JOIN_AVATAR),
    (0xB6982D, REMOVE_PLAYER, FORGET_GUEST_ON_REMOVE),
    (0xB697FB, PAUSE_EXIT_GAME, DROP_GUEST_ON_MENU_EXIT),
)
GUEST_JOIN_CALLS = (
    (0xFB43F4, PAUSE_EXIT_GAME, DROP_GUEST_ON_MENU_EXIT),
    (0xDC2922, GET_GATEWAY_PLAYER, FORGET_GUEST_ON_GATEWAY_EXIT),
    (0xDC0FA8, STRING_INIT, GUEST_FIGURE_WARNING),
    (0xDC0FF9, STRING_INIT, GUEST_FIGURE_WARNING),
)


def guest_join_hooks(code_rva, state_rva):
    from coop_dungeon_invites import DUNGEON_INVITE_STATE_SIZE, FIND_PENDING_DUNGEON_INVITE
    from coop_editor import EDITOR_PLAYERS

    proxy = state_rva + PROXY_JOIN_PLAYERS
    editor_players = state_rva + GUEST_JOIN_STATE_SIZE + DUNGEON_INVITE_STATE_SIZE + EDITOR_PLAYERS
    figure = state_rva + SELECTED_FIGURE
    world_rejected = state_rva + WORLD_REJECTED_FIGURE
    base = code_rva + GET_IMAGE_BASE
    peer = code_rva + PEER
    prepare = code_rva + PREPARE_FIGURE

    # Reuse the collection's character validation before restoring a figure.
    # Keep the rejected SKU for the gateway warning when the world rules
    # block it. Other failures can still use the missing-figure warning.
    begin = f"""
        mov dword ptr [ebx + {proxy}], eax
        mov dword ptr [ebx + {world_rejected}], 0
        mov eax, dword ptr [ebx + {figure}]
        test eax, eax
        jz begin_done
        mov ecx, dword ptr [ebx + {rva(READER_RULES)}]
        test ecx, ecx
        jz begin_done
        call {rva(USE_READER_RULES)}
        test al, al
        sete dl
        movzx edx, dl
        mov ecx, dword ptr [ebx + {rva(AVATAR_READER)}]
        test ecx, ecx
        jz begin_done
        push 0
        mov eax, esp
        push edx
        push 0
        push eax
        push dword ptr [ebx + {figure}]
        push 0
        call {rva(IS_FIGURE_VALID)}
        pop edx
        test al, al
        jz validation_failed
        call {prepare}
        test eax, eax
        jz begin_done
        mov dword ptr [ebx + {proxy}], 0
        ret
    validation_failed:
        cmp edx, {FIGURE_WORLD_SKU_ONLY}
        je record_mismatch
        sub edx, {FIGURE_WRONG_PLAYSET}
        cmp edx, {FIGURE_CROSSOVER_LOCKED - FIGURE_WRONG_PLAYSET}
        ja begin_done
    record_mismatch:
        mov eax, dword ptr [ebx + {figure}]
        mov dword ptr [ebx + {world_rejected}], eax
    begin_done:
        ret
    """

    # The join callback needs an entity to set up the guest's viewport even
    # when the virtual base is empty. The game's proxy provides that entity.
    avatar = f"""
        push ebx
        push esi
        mov esi, ecx
        call {base}
        cmp esi, dword ptr [ebx + {proxy}]
        jne stock_avatar
        cmp dword ptr [esp + 16], 4
        jae stock_avatar
        call {peer}
        cmp eax, dword ptr [esp + 16]
        je use_proxy
        lea eax, [ebx + {rva(PICK_JOIN_AVATAR_RETURN)}]
        cmp eax, dword ptr [esp + 8]
        jne stock_avatar
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [esp + 16]
        je stock_avatar
    use_proxy:
        lea eax, [ebx + {rva(PROXY_AVATAR)}]
        mov ecx, dword ptr [esp + 12]
        push eax
        call {rva(STRING_INIT)}
        pop esi
        pop ebx
        ret 8
    stock_avatar:
        mov ecx, esi
        pop esi
        pop ebx
        jmp {rva(PICK_AVATAR)}
    """

    # The collection uses the optional second argument to query the proxy
    # and pause state or to confirm the guest's chosen figure.
    command = f"""
        push ebx
        push esi
        push edi
        push ecx
        mov esi, dword ptr [esp + 20]
        call {base}
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        cmp eax, 2
        jne stock_reader
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        mov edi, eax
        push 2
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp edi, 4
        jae rejected
        cmp eax, -2
        je paused
        cmp eax, -3
        je menu_bumpers
        cmp eax, -4
        je mouse_tool_wheel
        cmp eax, -5
        je pause_in_background
        cmp eax, -6
        je resume_in_background
        cmp eax, -7
        je shared_viewport
        cmp eax, -8
        je dungeon_invite
        cmp eax, -10
        je shared_editor
        cmp eax, -11
        je collection_navigation
        cmp eax, -12
        je collection_tab_buttons
        mov ecx, dword ptr [ebx + {proxy}]
        test ecx, ecx
        jz rejected
        cmp ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        jne rejected
        push eax
        call {peer}
        cmp eax, edi
        pop edi
        jne rejected
        cmp edi, -9
        je rejected_figure
        cmp edi, -1
        je accepted
        cmp edi, 1000000
        jb rejected
        cmp edi, 2000000
        jae rejected
        push dword ptr [ebx + {figure}]
        mov dword ptr [ebx + {figure}], edi
        call {prepare}
        pop edx
        test eax, eax
        jz restore_previous
        mov dword ptr [ebx + {proxy}], 0
        mov dword ptr [ebx + {world_rejected}], 0
        jmp accepted
    restore_previous:
        mov dword ptr [ebx + {figure}], edx
    rejected:
        xor eax, eax
        jmp push_result
    paused:
        movzx eax, byte ptr [ebx + edi + {rva(PLAYER_PAUSED)}]
        jmp push_result
    menu_bumpers:
        mov eax, edi
        call {code_rva + READ_MENU_BUMPERS}
        jmp push_result
    collection_navigation:
        mov eax, edi
        call {code_rva + READ_COLLECTION_NAVIGATION}
        jmp push_result
    collection_tab_buttons:
        mov eax, edi
        call {code_rva + READ_COLLECTION_TAB_BUTTONS}
        jmp push_result
    mouse_tool_wheel:
        mov eax, edi
        call {code_rva + USE_MOUSE_TOOL_WHEEL}
        jmp push_result
    pause_in_background:
        mov eax, edi
        call {code_rva + PAUSE_IN_BACKGROUND}
        jmp push_result
    resume_in_background:
        mov eax, edi
        call {code_rva + RESUME_IN_BACKGROUND}
        jmp push_result
    shared_viewport:
        call {peer}
        cmp eax, 4
        jae rejected
        jmp check_viewport_count
    shared_editor:
        mov eax, dword ptr [ebx + {editor_players}]
        test eax, eax
        jz rejected
        cmp eax, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        jne rejected
    check_viewport_count:
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 1
        jne rejected
        jmp accepted
    dungeon_invite:
        call {code_rva + FIND_PENDING_DUNGEON_INVITE}
        cmp edx, edi
        jne rejected
        jmp push_result
    rejected_figure:
        mov eax, dword ptr [ebx + {world_rejected}]
        jmp push_result
    accepted:
        mov eax, 1
    push_result:
        push eax
        push esi
        call {rva(LUA_PUSH_INTEGER)}
        add esp, 8
        mov eax, 1
        pop ecx
        pop edi
        pop esi
        pop ebx
        ret 4
    stock_reader:
        pop ecx
        pop edi
        pop esi
        pop ebx
        jmp {code_rva + READER_SKU}
    """
    return (
        (BEGIN_GUEST_JOIN, begin),
        (JOIN_AVATAR, avatar),
        (READER_JOIN_COMMAND, command),
    )


def guest_figure_warning_hook(code_rva, state_rva):
    # EDI is the player at the two native missing-avatar popup call sites.
    # Only substitute the dialog key for the guest currently using a proxy.
    return GUEST_FIGURE_WARNING, f"""
        push ebx
        push ecx
        call {code_rva + GET_IMAGE_BASE}
        cmp dword ptr [ebx + {state_rva + WORLD_REJECTED_FIGURE}], 0
        je show_warning
        mov eax, dword ptr [ebx + {state_rva + PROXY_JOIN_PLAYERS}]
        test eax, eax
        jz show_warning
        cmp eax, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        jne show_warning
        call {code_rva + PEER}
        cmp eax, edi
        jne show_warning
        lea eax, [ebx + {rva(MISMATCHED_TOYS_P2)}]
        mov dword ptr [esp + 12], eax
    show_warning:
        pop ecx
        pop ebx
        jmp {rva(STRING_INIT)}
    """


def guest_spawn_hook():
    # Use the same live list as GamePlayers' spawn update. The entry points
    # to the new avatar and can outlive its choreography during swap cleanup.
    # The stock update also tracks a reveal deadline for spawns without a
    # choreography handle, and clears it when the avatar can be shown.
    # EAX is the guest slot, EDX the avatar receiving gameplay input.
    return IS_GUEST_SPAWNING, f"""
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        mov ecx, dword ptr [ecx + 0x1f4]
    next_spawn:
        test ecx, ecx
        jz no_spawn
        push ecx
        mov ecx, dword ptr [ecx + 8]
        test ecx, ecx
        jz continue_scan
        cmp eax, dword ptr [ecx]
        jne continue_scan
        cmp edx, dword ptr [ecx + 0x24]
        jne continue_scan
        test byte ptr [ecx + 0x2d], 0x20
        jz continue_scan
        test byte ptr [ecx + 0x2d], 4
        jnz continue_scan
        mov eax, dword ptr [ecx + 0x10]
        test eax, eax
        jz check_reveal
        add esp, 4
        push eax
        call {rva(IS_SPAWN_CHOREOGRAPHY_PLAYING)}
        add esp, 4
        movzx eax, al
        ret
    check_reveal:
        xorps xmm0, xmm0
        comiss xmm0, dword ptr [ecx + 0x44]
        setb al
        movzx eax, al
        add esp, 4
        ret
    continue_scan:
        pop ecx
        mov ecx, dword ptr [ecx]
        jmp next_spawn
    no_spawn:
        xor eax, eax
        ret
    """


def guest_resume_hooks(code_rva, state_rva):
    base = code_rva + GET_IMAGE_BASE
    pad = state_rva + PAD_ID
    saved_pad = state_rva + SAVED_GUEST_PAD
    next_attempt = state_rva + NEXT_REJOIN
    tick = rva(GET_TICK_COUNT_IAT)
    forget = code_rva + FORGET_GUEST_FOR_SLOT
    clear_rejoin = code_rva + CLEAR_GUEST_REJOIN
    clear_attempt = code_rva + CLEAR_GUEST_JOIN_ATTEMPT

    # Reuse the normal join and figure restoration path once the next world
    # can receive a player. Keep waiting if the original controller is away.
    resume = f"""
        push edi
        cmp dword ptr [ebx + {saved_pad}], 0
        je no_resume
        call {rva(IS_FRONTEND_WORLD)}
        test al, al
        jz check_handoff
        call {clear_rejoin}
        jmp no_resume
    check_handoff:
        cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], 0
        jne no_resume
        call {code_rva + CHECK_WORLD}
        test eax, eax
        jz no_resume
        call dword ptr [ebx + {tick}]
        sub eax, dword ptr [ebx + {next_attempt}]
        js no_resume
        mov eax, dword ptr [ebx + {saved_pad}]
        mov dword ptr [ebx + {pad}], eax
        call {code_rva + FIND_JOIN_PAD}
        test eax, eax
        jz no_resume
        mov edi, edx
        mov ecx, esi
        push edi
        call {rva(SLOT_FOR_DEVICE)}
        cmp eax, 4
        jae resume_ready
        push eax
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        pop edx
        cmp eax, edx
        je resume_ready
        mov ecx, esi
        push edx
        call {rva(UNBIND_SLOT)}
    resume_ready:
        call dword ptr [ebx + {tick}]
        add eax, {REJOIN_RETRY_MS}
        mov dword ptr [ebx + {next_attempt}], eax
        mov eax, edi
        pop edi
        ret
    no_resume:
        mov eax, -1
        pop edi
        ret
    """

    remember = f"""
        mov eax, dword ptr [ebx + {pad}]
        mov dword ptr [ebx + {saved_pad}], eax
        call dword ptr [ebx + {tick}]
        add eax, {REJOIN_RETRY_MS}
        mov dword ptr [ebx + {next_attempt}], eax
        ret
    """

    explicit_remove = f"""
        push ebx
        push ecx
        call {base}
        push 1
        push dword ptr [esp + 16]
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        call {forget}
        pop ecx
        pop ebx
        jmp {rva(REMOVE_PLAYER)}
    """

    explicit_gateway_exit = f"""
        push dword ptr [esp + 4]
        call {rva(GET_GATEWAY_PLAYER)}
        push ebx
        push eax
        call {base}
        mov eax, dword ptr [esp]
        call {forget}
        pop eax
        pop ebx
        ret 4
    """

    forget_slot = f"""
        cmp eax, 4
        jae forget_done
        push eax
        call {code_rva + PEER}
        pop edx
        cmp eax, edx
        jne forget_done
        jmp {clear_rejoin}
    forget_done:
        ret
    """

    # Forget the pending drop-in at the main-menu boundary. Keep the chosen
    # figure so it can still be reused when the guest joins by pressing Start.
    clear = f"""
        xor eax, eax
        mov dword ptr [ebx + {saved_pad}], eax
        mov dword ptr [ebx + {next_attempt}], eax
        mov dword ptr [ebx + {state_rva + QUEUED_GUEST_PAD}], eax
        jmp {clear_attempt}
    """

    clear_attempt_state = f"""
        xor eax, eax
        mov dword ptr [ebx + {state_rva + PROXY_JOIN_PLAYERS}], eax
        mov dword ptr [ebx + {state_rva + WORLD_REJECTED_FIGURE}], eax
        mov dword ptr [ebx + {state_rva + JOIN_REQUEST_PENDING}], eax
        ret
    """
    # Use the same virtual method as RemovePlayer so the dropout hook can
    # release the guest's controller and preserve the primary's profile.
    exit_to_menu = f"""
        push ebx
        call {base}
        call {clear_rejoin}
        call {code_rva + PEER}
        cmp eax, 4
        jae exit_game
        mov ecx, dword ptr [ebx + {rva(FRONTEND_LAYER)}]
        test ecx, ecx
        jz exit_game
        mov edx, dword ptr [ecx]
        push eax
        call dword ptr [edx + {REMOVE_PLAYER_VFUNC}]
    exit_game:
        pop ebx
        jmp {rva(PAUSE_EXIT_GAME)}
    """
    return (
        (RESUME_GUEST_JOIN, resume),
        (REMEMBER_GUEST_JOIN, remember),
        (CLEAR_GUEST_JOIN_ATTEMPT, clear_attempt_state),
        (FORGET_GUEST_ON_REMOVE, explicit_remove),
        (FORGET_GUEST_ON_GATEWAY_EXIT, explicit_gateway_exit),
        (FORGET_GUEST_FOR_SLOT, forget_slot),
        (CLEAR_GUEST_REJOIN, clear),
        (DROP_GUEST_ON_MENU_EXIT, exit_to_menu),
    )
