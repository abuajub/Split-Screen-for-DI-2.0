"""Route menus, editor input and cursor requests to the local player who owns them."""

from build_toybox_test import GAME_PLAYERS, GET_IMAGE_BASE, INPUT_DRIVER, WINDOWS_INPUT_VTABLE, XINPUT_DEVICE_VTABLE, rva
from coop_collection_native import LUA_CHECK_PLAYER, PEER, PLAYER_OF_AVATAR
from coop_player_slot import GET_SLOT

READ_MENU_GAMEPAD = 0x5340
READ_MENU_BUMPERS = 0x53C0
USE_MOUSE_TOOL_WHEEL = 0x5400
LOAD_PLAYER_TOOL_WHEEL = 0x5500
PAUSE_CURSOR_EVENT = 0x5600
RESUME_CURSOR_EVENT = 0x5700
PAUSE_IN_BACKGROUND = 0x5800
RESUME_IN_BACKGROUND = 0x5880
EDITOR_CURSOR_OWNER = 0x5900

LOAD_SCREEN_DEFINITION = 0x124BB70
COPY_SCREEN_PATH = 0x41AD90
TOOL_SELECT_NAME = 0x1667320
COMPARE_STRINGS = 0x42C06F
PAUSE_EVENT = 0x109E370
RESUME_EVENT = 0x10A3500
PAUSE_GAME = 0x12363F0
RESUME_IF_PAUSED = 0x1234390
GET_EDITOR_SERVICE = 0xAB67E0
EDITOR_CURSOR_DONE = 0xEF5496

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
    (0xB69CC4, 0xB326A0, 0x5C00),  # Activity_AcceptInvite
    (0xB69CD9, 0xB327B0, 0x5C80),  # Activity_StartNetworkActivity
)

MENU_INPUT_CALLS = (
    (0x125554C, LOAD_SCREEN_DEFINITION, LOAD_PLAYER_TOOL_WHEEL),
    (0xA9C7E4, PAUSE_EVENT, PAUSE_CURSOR_EVENT),
    (0xA9C800, RESUME_EVENT, RESUME_CURSOR_EVENT),
    (0xEF546C, GET_EDITOR_SERVICE, EDITOR_CURSOR_OWNER),
)
MENU_INPUT_POINTERS = tuple(
    entry
    for location in (0x169562C, 0x16957B4, 0x16FE404, 0x16FEC94, 0x16FFEC4)
    for entry in ((location, PAUSE_EVENT, PAUSE_CURSOR_EVENT), (location + 8, RESUME_EVENT, RESUME_CURSOR_EVENT))
) + tuple((site, target, offset) for site, target, offset, _ in CURSOR_DRIVER_METHODS) + GUEST_ACTIONS


def menu_input_hooks(code_rva, cursor_scope):
    base = code_rva + GET_IMAGE_BASE
    driver = rva(INPUT_DRIVER)
    pad = code_rva + READ_MENU_GAMEPAD
    mouse = code_rva + USE_MOUSE_TOOL_WHEEL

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

    mouse_wheel = f"""
        push edi
        mov edi, eax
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
        jne definition_loaded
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

    # All PC edit-mode entry paths share this cursor check. Bypass just the
    # cursor acquisition for P2, including the flag that would release it.
    editor_cursor = f"""
        call {rva(GET_EDITOR_SERVICE)}
        push ebx
        call {base}
        call {code_rva + PEER}
        cmp eax, 4
        jae editor_checked
        push eax
        push dword ptr [esp + 20]
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PLAYER_OF_AVATAR)}
        pop edx
        cmp eax, edx
        jne editor_checked
        lea eax, [ebx + {rva(EDITOR_CURSOR_DONE)}]
        mov dword ptr [esp + 4], eax
    editor_checked:
        pop ebx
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

    def run_guest_action(original):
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
            call {rva(original)}
            dec dword ptr [ebx + {cursor_scope}]
            pop ecx
            pop edi
            pop ebx
            ret 4
        stock_action:
            pop ecx
            pop edi
            pop ebx
            jmp {rva(original)}
        """

    hooks = (
        (READ_MENU_GAMEPAD, get_pad),
        (READ_MENU_BUMPERS, bumpers),
        (USE_MOUSE_TOOL_WHEEL, mouse_wheel),
        (LOAD_PLAYER_TOOL_WHEEL, load_wheel),
        (PAUSE_CURSOR_EVENT, preserve_cursor(PAUSE_EVENT)),
        (RESUME_CURSOR_EVENT, preserve_cursor(RESUME_EVENT)),
        (PAUSE_IN_BACKGROUND, pause_without_cursor),
        (RESUME_IN_BACKGROUND, resume_without_cursor),
        (EDITOR_CURSOR_OWNER, editor_cursor),
    )
    hooks += tuple((offset, gate_cursor_driver(target, arg_size)) for _, target, offset, arg_size in CURSOR_DRIVER_METHODS)
    return hooks + tuple((offset, run_guest_action(target)) for _, target, offset in GUEST_ACTIONS)
