"""Route menus, editor input and cursor requests to the local player who owns them."""

from build_toybox_test import (
    FRONTEND_LAYER, GAME_PLAYERS, GET_IMAGE_BASE, INPUT_DRIVER, IS_FRONTEND_WORLD,
    PRIMARY_PLAYER, WINDOWS_INPUT_VTABLE, XINPUT_DEVICE_VTABLE, rva,
)
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER, PLAYER_OF_AVATAR
from coop_player_slot import GET_SLOT, LUA_PUSH_INTEGER

READ_COLLECTION_NAVIGATION = 0x520
READ_MENU_GAMEPAD = 0x5380
READ_MENU_BUMPERS = 0x53D0
USE_MOUSE_TOOL_WHEEL = 0x5400
READ_COLLECTION_TAB_BUTTONS = 0x54A0
LOAD_PLAYER_TOOL_WHEEL = 0x5500
PAUSE_CURSOR_EVENT = 0x5600
RESUME_CURSOR_EVENT = 0x5700
PAUSE_IN_BACKGROUND = 0x5800
RESUME_IN_BACKGROUND = 0x5880
EDITOR_CURSOR_OWNER = 0x5900
ACCEPT_LOCAL_TRAVEL = 0x5D00
MATCH_TRAVEL_ACTIVITY = 0x5EBC
QUEUE_MENU_BUTTON_IF_BOUND = 0x60A0
EDITOR_MOUSE_INPUT = 0x65A0
PAUSE_WORLD_FOR_CHARACTER_SCREEN = 0x75A0

LOAD_SCREEN_DEFINITION = 0x124BB70
COPY_SCREEN_PATH = 0x41AD90
TOOL_SELECT_NAME = 0x1667320
COMPARE_STRINGS = 0x42C06F
FIND_PLAYER_SCREEN = 0x1240C40
VIRTUAL_READER_SCREEN = 0x15BF18C
REVIVE_SCREEN = 0x1667424
WORLD_CLOCK = 0x1A440A0
PAUSE_EVENT = 0x109E370
RESUME_EVENT = 0x10A3500
PAUSE_GAME = 0x12363F0
RESUME_IF_PAUSED = 0x1234390
GET_EDITOR_SERVICE = 0xAB67E0
EDITOR_SHOW_CURSOR = 0xEF5485
EDITOR_CURSOR_DONE = 0xEF5496
ACCEPT_INVITE = 0xB326A0
ACTIVITY_MANAGER = 0x1A60178
FIND_ACTIVITY_BY_ID = 0xD91BD0
GET_AVATAR_ACTIVITY = 0xD91B80
REPLY_TO_ACTIVITY = 0xD960C0
ALL_PLAYERS_ACCEPTED = 0xD8C7D0
START_ACTIVITY = 0xD962B0
LEVEL_CHANGE_REQUEST = 0x169C180
GET_OBJECT_EDITOR = 0xB0E300
GET_AVATAR_EDITOR = 0xEB6BA0
QUEUE_MENU_BUTTON = 0x4A3000
BUTTON_BINDING_BUCKET_COUNT = 0x264
WINDOW_HAS_FOCUS = 0x19AE0A2
GET_ASYNC_KEY_STATE = 0x156F368

CURSOR_DRIVER_METHODS = (
    (0x15BEC04, 0x4A0480, 0x5980, 0),  # Show
    (0x15BEC08, 0x4A0490, 0x59C0, 0),  # Hide
    (0x15BEC0C, 0x4A04A0, 0x5A00, 4),  # Force visibility
    (0x15BEC10, 0x4A04B0, 0x5A40, 0),  # Toggle
)
GUEST_ACTIONS = (
    (0xB696CE, 0xB32B10, 0x5A80),  # Door_SlotSelected
    (0xB69C2E, 0xB32590, 0x5B00),  # Activity_StartLocalActivity
    (0xB69C47, 0xB65470, 0x5B80),  # Activity_StartActivityInvite
    (0xB69CC4, ACCEPT_INVITE, 0x5C00),  # Activity_AcceptInvite
    (0xB69CD9, 0xB327B0, 0x5C80),  # Activity_StartNetworkActivity
)

MENU_INPUT_CALLS = (
    (0xB2E59A, QUEUE_MENU_BUTTON, QUEUE_MENU_BUTTON_IF_BOUND),
    (0x125554C, LOAD_SCREEN_DEFINITION, LOAD_PLAYER_TOOL_WHEEL),
    (0xA9C7E4, PAUSE_EVENT, PAUSE_CURSOR_EVENT),
    (0xA9C800, RESUME_EVENT, RESUME_CURSOR_EVENT),
    (0xEF546C, GET_EDITOR_SERVICE, EDITOR_CURSOR_OWNER),
)
MENU_INPUT_INLINE_CALLS = (
    (0x6BDB1C, bytes.fromhex("8b46188b4e10"), PAUSE_WORLD_FOR_CHARACTER_SCREEN),
)
MENU_INPUT_POINTERS = tuple(
    entry
    for location in (0x169562C, 0x16957B4, 0x16FE404, 0x16FEC94, 0x16FFEC4)
    for entry in ((location, PAUSE_EVENT, PAUSE_CURSOR_EVENT), (location + 8, RESUME_EVENT, RESUME_CURSOR_EVENT))
) + tuple((site, target, offset) for site, target, offset, _ in CURSOR_DRIVER_METHODS) + GUEST_ACTIONS


def menu_input_hooks(code_rva, cursor_scope):
    from coop_editor import EDITOR_SCREEN_DEFINITION

    base = code_rva + GET_IMAGE_BASE
    driver = rva(INPUT_DRIVER)
    pad = code_rva + READ_MENU_GAMEPAD
    mouse = code_rva + USE_MOUSE_TOOL_WHEEL

    # UI_ButtonQueue can select an input object with no bindings as focus
    # returns to in-game co-op. The stock lookup divides by its bucket count.
    queue_button_if_bound = f"""
        cmp dword ptr [ecx + {BUTTON_BINDING_BUCKET_COUNT}], 0
        je unbound
        jmp {rva(QUEUE_MENU_BUTTON)}
    unbound:
        ret 4
    """

    # Resolve the same slot used by gameplay, including the single-pad
    # keyboard handoff and the joining player's exclusive XInput binding.
    get_pad = f"""
        cmp eax, 4
        jae no_pad
        mov ecx, dword ptr [ebx + {driver}]
        test ecx, ecx
        jz no_pad
        push eax
        call {code_rva + GET_SLOT}
        test eax, eax
        jz no_pad
        mov ecx, dword ptr [ebx + {driver}]
        cmp eax, dword ptr [ecx + 0x410]
        jne validate_pad
        mov eax, dword ptr [eax + 0x240]
        test eax, eax
        jz no_pad
    validate_pad:
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne no_pad
        cmp byte ptr [eax + 0x284], 0
        je no_pad
        ret
    no_pad:
        xor eax, eax
        ret
    """

    # These are the current states written by the XInput update for
    # ButtonMask 0x0100 (LB) and 0x0200 (RB).
    bumpers = f"""
        call {pad}
        test eax, eax
        jz no_buttons
        movzx edx, byte ptr [eax + 0x21]
        movzx eax, byte ptr [eax + 0x1f]
        lea eax, [eax + edx*2]
    no_buttons:
        ret
    """

    # The stock XInput update records LB, Y and the two triggers as digital
    # buttons. Trigger state uses the game's normal XInput threshold.
    collection_tab_buttons = f"""
        call {pad}
        test eax, eax
        jz no_tab_buttons
        movzx ecx, byte ptr [eax + 0x23]
        movzx edx, byte ptr [eax + 0x25]
        lea ecx, [ecx + edx*2]
        movzx edx, byte ptr [eax + 0x1d]
        movzx eax, byte ptr [eax + 0x1f]
        lea eax, [eax + ecx*2]
        lea eax, [eax + edx*8]
    no_tab_buttons:
        ret
    """

    # The reader is player-based, but its movie does not always receive the
    # mapped vertical actions. Poll the owning pad and the primary keyboard.
    collection_navigation = f"""
        push esi
        push edi
        xor esi, esi
        cmp byte ptr [ebx + {rva(WINDOW_HAS_FOCUS)}], 0
        je navigation_done
        mov edi, eax
        call {pad}
        test eax, eax
        jz check_keyboard
        movzx esi, byte ptr [eax + 0x11]
        movzx ecx, byte ptr [eax + 0x15]
        lea esi, [esi + ecx*2]
        movss xmm0, dword ptr [eax + 0x3c]
        mov ecx, 0x3f0ccccd
        movd xmm1, ecx
        comiss xmm0, xmm1
        jbe check_stick_down
        or esi, 2
        jmp check_keyboard
    check_stick_down:
        or ecx, 0x80000000
        movd xmm1, ecx
        comiss xmm1, xmm0
        jbe check_keyboard
        or esi, 1
    check_keyboard:
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        xor eax, eax
        test ecx, ecx
        jz compare_owner
        call {rva(PRIMARY_PLAYER)}
    compare_owner:
        cmp eax, edi
        jne navigation_done
        push 0x28
        call dword ptr [ebx + {rva(GET_ASYNC_KEY_STATE)}]
        test ax, ax
        jns check_arrow_up
        or esi, 1
    check_arrow_up:
        push 0x26
        call dword ptr [ebx + {rva(GET_ASYNC_KEY_STATE)}]
        test ax, ax
        jns navigation_done
        or esi, 2
    navigation_done:
        mov eax, esi
        pop edi
        pop esi
        ret
    """

    mouse_wheel = f"""
        push edi
        mov edi, eax
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz controller_wheel
        cmp dword ptr [ecx + 0x9c], 1
        je solo_wheel
        call {code_rva + PEER}
        cmp eax, edi
        je controller_wheel
        mov eax, edi
        call {pad}
        test eax, eax
        jz keyboard_wheel
        mov ecx, dword ptr [ebx + {driver}]
        mov edx, dword ptr [ecx + 0x410]
        test edx, edx
        jz controller_wheel
        cmp dword ptr [eax + 0x240], edx
        jne controller_wheel
        jmp last_input
    solo_wheel:
        mov ecx, dword ptr [ebx + {driver}]
        test ecx, ecx
        jz controller_wheel
    last_input:
        mov eax, dword ptr [ecx]
        call dword ptr [eax + 0xb4]
        movzx eax, al
        pop edi
        ret
    keyboard_wheel:
        mov eax, 1
        pop edi
        ret
    controller_wheel:
        xor eax, eax
        pop edi
        ret
    """

    # By the time the layout chooses a P1/P2H/P2V path, all three paths
    # for this screen instance should refer to its owner's wheel variant.
    load_wheel = f"""
        push esi
        mov esi, ecx
        push dword ptr [esp + 16]
        push dword ptr [esp + 16]
        push dword ptr [esp + 16]
        call {rva(LOAD_SCREEN_DEFINITION)}
        push ebx
        call {base}
        mov eax, dword ptr [esi + 0x0c]
        test eax, eax
        jz definition_loaded
        lea edx, [ebx + {rva(TOOL_SELECT_NAME)}]
        push edx
        push eax
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        jne check_editor_definition
        mov eax, dword ptr [esi + 0x34]
        cmp eax, 4
        jae definition_loaded
        call {mouse}
        test eax, eax
        jz select_controller
        lea eax, [esi + 0x18]
        push eax
        lea ecx, [esi + 0x1c]
        call {rva(COPY_SCREEN_PATH)}
        lea eax, [esi + 0x18]
        jmp copy_last_path
    select_controller:
        lea eax, [esi + 0x1c]
        push eax
        lea ecx, [esi + 0x18]
        call {rva(COPY_SCREEN_PATH)}
        lea eax, [esi + 0x1c]
    copy_last_path:
        push eax
        lea ecx, [esi + 0x20]
        call {rva(COPY_SCREEN_PATH)}
        jmp definition_loaded
    check_editor_definition:
        call {code_rva + EDITOR_SCREEN_DEFINITION}
    definition_loaded:
        pop ebx
        pop esi
        ret 12
    """

    def preserve_cursor(original):
        # Stock pause notifications overwrite a shared Win32 cursor flag
        # even when another player's menu initiated the request.
        return f"""
            push ebx
            push esi
            push edi
            mov esi, ecx
            call {base}
            mov edi, dword ptr [ebx + {driver}]
            test edi, edi
            jz stock_event
            lea eax, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
            cmp dword ptr [edi], eax
            jne stock_event
            cmp dword ptr [ebx + {cursor_scope}], 0
            jne preserve
            call {code_rva + PEER}
            cmp eax, 4
            jae stock_event
            mov edx, dword ptr [esp + 16]
            cmp eax, dword ptr [edx + 0x10]
            jne stock_event
        preserve:
            movzx eax, byte ptr [edi + 0x208]
            push eax
            push dword ptr [esp + 20]
            mov ecx, esi
            call {rva(original)}
            pop edx
            cmp edi, dword ptr [ebx + {driver}]
            jne event_done
            mov byte ptr [edi + 0x208], dl
        event_done:
            pop edi
            pop esi
            pop ebx
            ret 4
        stock_event:
            mov ecx, esi
            pop edi
            pop esi
            pop ebx
            jmp {rva(original)}
        """

    # The game's synchronous pause notification still runs for a player
    # paused on behalf of the other local player's menu.
    pause_without_cursor = f"""
        inc dword ptr [ebx + {cursor_scope}]
        push 0
        push 0
        push eax
        call {rva(PAUSE_GAME)}
        add esp, 12
        dec dword ptr [ebx + {cursor_scope}]
        movzx eax, al
        ret
    """
    resume_without_cursor = f"""
        inc dword ptr [ebx + {cursor_scope}]
        push eax
        call {rva(RESUME_IF_PAUSED)}
        add esp, 4
        dec dword ptr [ebx + {cursor_scope}]
        xor eax, eax
        ret
    """

    # Stop the simulation clock while the host's character screen exists.
    # The UI and real-time clocks continue, and stock pause state stays intact.
    pause_world_for_character_screen = f"""
        push ebx
        push edi
        call {base}
        lea eax, [ebx + {rva(WORLD_CLOCK)}]
        cmp esi, eax
        jne advance_clock
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz advance_clock
        cmp dword ptr [ecx + 0x98], 2
        jne advance_clock
        cmp dword ptr [ecx + 0x9c], 2
        jne advance_clock
        mov edi, dword ptr [ebx + {rva(FRONTEND_LAYER)}]
        test edi, edi
        jz advance_clock
        call {rva(IS_FRONTEND_WORLD)}
        test al, al
        jnz advance_clock
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae advance_clock
        push eax
        push 0
        push eax
        lea edx, [ebx + {rva(VIRTUAL_READER_SCREEN)}]
        push edx
        mov ecx, edi
        call {rva(FIND_PLAYER_SCREEN)}
        pop edx
        test eax, eax
        jnz freeze_clock
        push 0
        push edx
        lea eax, [ebx + {rva(REVIVE_SCREEN)}]
        push eax
        mov ecx, edi
        call {rva(FIND_PLAYER_SCREEN)}
        test eax, eax
        jz advance_clock
    freeze_clock:
        xor eax, eax
        mov dword ptr [esi + 0x10], eax
        mov dword ptr [esi + 0x28], eax
    advance_clock:
        pop edi
        pop ebx
        mov eax, dword ptr [esi + 0x18]
        mov ecx, dword ptr [esi + 0x10]
        ret
    """

    # Acquire the editor's normal cursor reference for the keyboard/mouse
    # owner even if the guest used a controller most recently.
    editor_cursor = f"""
        call {rva(GET_EDITOR_SERVICE)}
        push eax
        push ebx
        push edi
        call {base}
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz editor_checked
        push dword ptr [esp + 24]
        call {rva(PLAYER_OF_AVATAR)}
        mov edi, eax
        cmp edi, 4
        jae editor_checked
        call {code_rva + PEER}
        cmp eax, edi
        je skip_editor_cursor
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, edi
        jne editor_checked
        lea eax, [ebx + {rva(EDITOR_SHOW_CURSOR)}]
        jmp route_editor_cursor
    skip_editor_cursor:
        lea eax, [ebx + {rva(EDITOR_CURSOR_DONE)}]
    route_editor_cursor:
        mov dword ptr [esp + 12], eax
    editor_checked:
        pop edi
        pop ebx
        pop eax
        ret
    """

    def gate_cursor_driver(original, arg_size):
        return f"""
            push ebx
            call {base}
            cmp dword ptr [ebx + {cursor_scope}], 0
            pop ebx
            jne preserve_cursor
            jmp {rva(original)}
        preserve_cursor:
            mov al, byte ptr [ecx + 0x209]
            {"ret 4" if arg_size else "ret"}
        """

    def run_guest_action(target):
        return f"""
            push ebx
            push edi
            push ecx
            call {base}
            call {code_rva + PEER}
            cmp eax, 4
            jae stock_action
            mov edi, eax
            push 1
            push dword ptr [esp + 20]
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            cmp eax, edi
            jne stock_action
            inc dword ptr [ebx + {cursor_scope}]
            mov ecx, dword ptr [esp]
            push dword ptr [esp + 16]
            call {target}
            dec dword ptr [ebx + {cursor_scope}]
            pop ecx
            pop edi
            pop ebx
            ret 4
        stock_action:
            pop ecx
            pop edi
            pop ebx
            jmp {target}
        """

    # A local door transfer has one live activity owned by the sender. Use
    # the stock response first so it can also update the door's participant
    # flags, then finish the transition when the engine marks everyone ready.
    accept_local_travel = f"""
        push ebx
        push esi
        push edi
        push ebp
        push ecx
        mov esi, dword ptr [esp + 24]
        call {base}
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        cmp eax, 3
        jne stock_accept
        push 3
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, 1
        jne stock_accept
        call {code_rva + PEER}
        cmp eax, 4
        jae stock_accept
        mov ebp, eax
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae stock_accept
        mov edi, eax
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, edi
        je player_slots_ready
        cmp eax, ebp
        jne stock_accept
        xchg edi, ebp
    player_slots_ready:
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        mov ecx, dword ptr [ecx + 0xe8]
        imul edi, edi, 0x48
        imul ebp, ebp, 0x48
        mov edi, dword ptr [ecx + edi + 0x40]
        mov ebp, dword ptr [ecx + ebp + 0x40]
        test edi, edi
        jz reject_travel
        test ebp, ebp
        jz reject_travel
        push 2
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        push eax
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        test ecx, ecx
        jz discard_id
        push eax
        call {rva(FIND_ACTIVITY_BY_ID)}
        test eax, eax
        jz discard_id
        cmp dword ptr [eax], ebp
        jne discard_id
        call {code_rva + MATCH_TRAVEL_ACTIVITY}
        jne discard_id
        lea ecx, [eax + 0x10]
        xor edx, edx
    find_recipient:
        cmp dword ptr [ecx + edx*4], edi
        je reply_to_travel
        inc edx
        cmp edx, 4
        jb find_recipient
        jmp discard_id
    reply_to_travel:
        push edx
        mov ecx, dword ptr [esp + 8]
        push esi
        call {rva(ACCEPT_INVITE)}
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        test ecx, ecx
        jz finish_stock_reply
        push dword ptr [esp + 4]
        call {rva(FIND_ACTIVITY_BY_ID)}
        pop edx
        test eax, eax
        jz discard_id_accepted
        cmp dword ptr [eax + 8], 4
        je discard_id_accepted
        cmp dword ptr [eax + 8], 3
        jne discard_id
        test byte ptr [eax + edx*4 + 0x30], 4
        jnz accepted_reply
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        push 1
        push edi
        push ebp
        call {rva(REPLY_TO_ACTIVITY)}
        pop eax
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        test ecx, ecx
        jz travel_accepted
        push eax
        call {rva(FIND_ACTIVITY_BY_ID)}
        test eax, eax
        jz travel_accepted
        cmp dword ptr [eax + 8], 4
        je travel_accepted
        cmp dword ptr [eax + 8], 3
        jne reject_travel
        jmp check_travel_ready
    accepted_reply:
        add esp, 4
    check_travel_ready:
        push eax
        push eax
        call {rva(ALL_PLAYERS_ACCEPTED)}
        pop edi
        test al, al
        jz reject_travel
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        push ebp
        call {rva(GET_AVATAR_ACTIVITY)}
        cmp eax, edi
        jne reject_travel
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        push ebp
        call {rva(START_ACTIVITY)}
        jmp travel_accepted
    finish_stock_reply:
        add esp, 4
    discard_id_accepted:
        add esp, 4
    travel_accepted:
        mov eax, 1
        jmp push_travel_result
    discard_id:
        add esp, 4
    reject_travel:
        xor eax, eax
    push_travel_result:
        push eax
        push esi
        call {rva(LUA_PUSH_INTEGER)}
        add esp, 8
        mov eax, 1
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 4
    stock_accept:
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        jmp {rva(ACCEPT_INVITE)}
    """

    # EAX is the activity record. Preserve it and report a match via ZF.
    match_travel_activity = f"""
        cmp dword ptr [eax + 8], 3
        jne match_done
        cmp dword ptr [eax + 0x50], 0
        je no_match
        mov edx, dword ptr [eax + 0x54]
        test edx, edx
        jz no_match
        cmp byte ptr [edx], 0x40
        jne compare_name
        inc edx
    compare_name:
        push eax
        lea eax, [ebx + {rva(LEVEL_CHANGE_REQUEST)}]
        push eax
        push edx
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        pop eax
    match_done:
        ret
    no_match:
        or edx, 1
        ret
    """

    hooks = (
        (QUEUE_MENU_BUTTON_IF_BOUND, queue_button_if_bound),
        (READ_MENU_GAMEPAD, get_pad),
        (READ_MENU_BUMPERS, bumpers),
        (USE_MOUSE_TOOL_WHEEL, mouse_wheel),
        (READ_COLLECTION_TAB_BUTTONS, collection_tab_buttons),
        (READ_COLLECTION_NAVIGATION, collection_navigation),
        (LOAD_PLAYER_TOOL_WHEEL, load_wheel),
        (PAUSE_CURSOR_EVENT, preserve_cursor(PAUSE_EVENT)),
        (RESUME_CURSOR_EVENT, preserve_cursor(RESUME_EVENT)),
        (PAUSE_IN_BACKGROUND, pause_without_cursor),
        (RESUME_IN_BACKGROUND, resume_without_cursor),
        (PAUSE_WORLD_FOR_CHARACTER_SCREEN, pause_world_for_character_screen),
        (EDITOR_CURSOR_OWNER, editor_cursor),
    )
    hooks += tuple((offset, gate_cursor_driver(target, arg_size)) for _, target, offset, arg_size in CURSOR_DRIVER_METHODS)
    return hooks + tuple(
        (offset, run_guest_action(code_rva + ACCEPT_LOCAL_TRAVEL if target == ACCEPT_INVITE else rva(target)))
        for _, target, offset in GUEST_ACTIONS
    ) + (
        (ACCEPT_LOCAL_TRAVEL, accept_local_travel),
        (MATCH_TRAVEL_ACTIVITY, match_travel_activity),
    )


def editor_mouse_hook(code_rva):
    # The input driver updates absolute mouse coordinates but normally only
    # keyboard keys switch it away from controller mode. Treat mouse motion
    # and clicks as keyboard/mouse input while the primary player edits.
    return EDITOR_MOUSE_INPUT, f"""
        cmp byte ptr [esi + 0x20a], 0
        je editor_mouse_done
        mov al, byte ptr [esi + 0xec]
        or al, byte ptr [esi + 0xc5]
        or al, byte ptr [esi + 0xc7]
        or al, byte ptr [esi + 0xc9]
        jz editor_mouse_done
        push edi
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz finish_mouse_input
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae finish_mouse_input
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        mov edx, dword ptr [ecx + 0xe8]
        test edx, edx
        jz finish_mouse_input
        imul eax, eax, 0x48
        mov edi, dword ptr [edx + eax + 0x40]
        test edi, edi
        jz finish_mouse_input
        call {rva(GET_OBJECT_EDITOR)}
        test eax, eax
        jz finish_mouse_input
        mov ecx, eax
        push edi
        call {rva(GET_AVATAR_EDITOR)}
        test eax, eax
        jz finish_mouse_input
        mov byte ptr [esi + 0x488], 0
    finish_mouse_input:
        pop edi
    editor_mouse_done:
        ret
    """
