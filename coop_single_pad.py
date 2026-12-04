"""The 1.0 mod's Start hold, adapted to the 2.0 input driver."""

from build_toybox_test import (
    CHECK_WORLD, GAME_PLAYERS, GET_IMAGE_BASE, GET_TICK_COUNT_IAT, PENDING_REQUEST_SERVICE, PRIMARY_PLAYER,
    WINDOWS_INPUT_VTABLE, XINPUT_DEVICE_VTABLE, rva,
)
from coop_player_slot import BIND_SLOT, KEYBOARD_DEVICE_VTABLE, LOOKUP_JOIN_PAD, PAD_ID, SLOT_FOR_DEVICE, UNBIND_SLOT

HANDOFF_DRIVER = 76
HANDOFF_PRIMARY = 80
HANDOFF_SHARED_PAD = 84
HANDOFF_SINCE = 88
HANDOFF_JOINED = 92
CONSUMED_START = 96
RAW_START = 100
PREVIOUS_START = 104
PRIMARY_INPUT_MODE = 108
KEYBOARD_START = 112
HANDOFF_RETURN_PAD = 116
HANDOFF_GUEST_SLOT = 120
HOLD_DEVICE = 0x90
HOLD_SINCE = 0xA0
HOLD_FIRED = 0xB0

CHOOSE_PAD = 0x2000
CHECK_KEYBOARD_HANDOFF = 0xE40
FIND_PRIMARY_INPUT = 0x2160
FIND_KEYBOARD = 0x2200
FREE_JOIN_PAD = 0x2240
HANDOFF_PAD = 0x2300
SAMPLE_PAD_START = 0x540
UPDATE_PRIMARY_MODE = 0x2450
TRACK_HANDOFF = 0x2500
RESTORE_HANDOFF_PAD = 0x2640
MASK_START_RELEASE = 0x2700
PAUSE_GUARD = 0x2780
DROPOUT_PROFILE_PORT = 0x28B0
RECORD_GUEST_DROPOUT = 0x2960
GUEST_DROPOUT = 0x2A80
REFRESH_PLAYER_MAPPERS = 0x1E00
WATCHER_DEVICE = 0x1F00
UPDATE_KEYBOARD = 0x1FA0
WATCHER_ROUTES = (
    (0x1726FA8, 0x12DD3B0, 0x1E80),  # AnalogWatcher
    (0x1726FB8, 0x12DD3D0, 0x1EC0),  # ButtonWatcher
    (0x1727060, 0x12DD7A0, 0x1F60),  # MotionWatcher
)

PAD_RELEASED = 0x49EF00
KEYBOARD_UPDATE = 0x4A1ED0
GAME_USES_WIN32_CONTROLS = 0x1880241
CONTROLLER_BUTTON_COUNT = 19
PAUSE_ACTION = 0xCEF100
REMOVE_PLAYER_FROM_FRONTEND = 0xB317C0
XINPUT_GET_STATE = 0x1034EB6
XINPUT_START_MASK = 0x0010
START_BUTTON = 13
HOLD_MS = 1000
JOIN_TIMEOUT_MS = 15000
PAUSE_GUARD_MS = 300
PLAYER_MAPPER_MANAGER = 0x1AB5954
PLAYER_MAPPER_FOR_SLOT = 0x12DB260
SET_MAPPER_SLOT = 0x12DB0B0
SINGLE_PAD_POINTERS = (
    (0x15BF1D8, PAD_RELEASED, MASK_START_RELEASE),
    (0x1692990, PAUSE_ACTION, PAUSE_GUARD),
    (0x166AAB8, REMOVE_PLAYER_FROM_FRONTEND, GUEST_DROPOUT),
    (KEYBOARD_DEVICE_VTABLE + 0x7C, KEYBOARD_UPDATE, UPDATE_KEYBOARD),
) + WATCHER_ROUTES
SINGLE_PAD_CALLS = ((0x4A2BF4, XINPUT_GET_STATE, SAMPLE_PAD_START),)
SINGLE_PAD_INLINE_CALLS = (
    (0xB3181B, bytes.fromhex("8b118b829000000056ffd0"), DROPOUT_PROFILE_PORT),
)
# The PC build normally takes the EmptyController branch. Co-op needs the
# native KeyController in the roster when the only pad goes to player 2.
KEYBOARD_DEVICE_BRANCH = (0x4A3EE0, b"\x74\x46", b"\xeb\x46")


def single_pad_hooks(code_rva, state_rva, *, guest_join=False):
    from build_toybox_test import INPUT_DRIVER
    from coop_collection_native import PEER
    from coop_player_slot import GET_SLOT

    hold_device = state_rva + HOLD_DEVICE
    hold_since = state_rva + HOLD_SINCE
    hold_fired = state_rva + HOLD_FIRED
    driver = state_rva + HANDOFF_DRIVER
    primary = state_rva + HANDOFF_PRIMARY
    shared_pad = state_rva + HANDOFF_SHARED_PAD
    since = state_rva + HANDOFF_SINCE
    joined = state_rva + HANDOFF_JOINED
    consumed = state_rva + CONSUMED_START
    raw_start = state_rva + RAW_START
    previous_start = state_rva + PREVIOUS_START
    input_mode = state_rva + PRIMARY_INPUT_MODE
    keyboard_start = state_rva + KEYBOARD_START
    return_pad = state_rva + HANDOFF_RETURN_PAD
    guest_slot = state_rva + HANDOFF_GUEST_SLOT
    pad_id = state_rva + PAD_ID
    tick = rva(GET_TICK_COUNT_IAT)
    find_keyboard = code_rva + FIND_KEYBOARD
    find_primary = code_rva + FIND_PRIMARY_INPUT
    free_pad = code_rva + FREE_JOIN_PAD
    refresh_mappers = code_rva + REFRESH_PLAYER_MAPPERS
    primary_mode = code_rva + UPDATE_PRIMARY_MODE
    get_base = code_rva + GET_IMAGE_BASE
    players = rva(GAME_PLAYERS)
    record_guest = ""
    check_editor_press = ""
    wait_for_join = f"""
        call dword ptr [ebx + {tick}]
        sub eax, dword ptr [ebx + {since}]
        cmp eax, {JOIN_TIMEOUT_MS}
        jb track_done
    """
    clear_attempt = ""
    if guest_join:
        from coop_guest_join import CLEAR_GUEST_JOIN_ATTEMPT, JOIN_REQUEST_PENDING, REMEMBER_GUEST_JOIN

        # On the editor-opening frame a fresh physical press can be saved
        # immediately. Ordinary gameplay continues to require a Start hold.
        check_editor_press = f"""
            cmp byte ptr [esp + 4], 0
            je normal_hold
            bt dword ptr [ebx + {previous_start}], eax
            jnc select_device
            cmp dword ptr [ebx + eax*4 + {hold_device}], edi
            jne select_device
            cmp dword ptr [ebx + eax*4 + {hold_fired}], 0
            je select_device
        normal_hold:
        """
        record_guest = f"""
            cmp dword ptr [ebx + {joined}], 0
            jne track_done
            call {code_rva + REMEMBER_GUEST_JOIN}
        """
        # Native drop-in first queues a profile request, then may queue a
        # local-player add (type 1, 0x24-byte records). A pending add must
        # keep the controller even after the profile request has completed.
        wait_for_join = f"""
            cmp byte ptr [ebx + {state_rva + JOIN_REQUEST_PENDING}], 0
            jne track_done
            mov edx, dword ptr [ebx + {players}]
            mov ecx, dword ptr [edx + 0x24]
            test ecx, ecx
            jz restore_pad
            mov edx, dword ptr [edx + 0x20]
            test edx, edx
            jz restore_pad
        next_join_request:
            cmp dword ptr [edx + 4], 1
            je track_done
            add edx, 0x24
            dec ecx
            jnz next_join_request
        """
        clear_attempt = f"""
            cmp dword ptr [ebx + {joined}], 0
            jne restore_binding
            call {code_rva + CLEAR_GUEST_JOIN_ATTEMPT}
        restore_binding:
        """

    # Use the physical Start state from this frame's native input update,
    # before the game filters or synthesizes button events.
    choose = f"""
        push edi
        push ebp
        sub esp, 8
        mov dword ptr [esp + 4], eax
        cmp dword ptr [ebx + {driver}], 0
        jne clear_holds
        call {code_rva + CHECK_WORLD}
        test eax, eax
        jz clear_holds
        call dword ptr [ebx + {tick}]
        mov dword ptr [esp], eax
        xor ebp, ebp

    next_device:
        mov edi, dword ptr [esi + ebp*4 + 0x41c]
        test edi, edi
        jz skip_device
        lea eax, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [edi], eax
        jne skip_device
        cmp byte ptr [edi + 0x284], 0
        je skip_device
        mov eax, dword ptr [edi + 0x280]
        cmp eax, 4
        jae skip_device
        bt dword ptr [ebx + {raw_start}], eax
        jnc clear_device
        push eax
        mov eax, ebp
        call {free_pad}
        mov edx, eax
        pop eax
        test edx, edx
        jz clear_device
        {check_editor_press}
        cmp dword ptr [ebx + eax*4 + {hold_device}], edi
        jne begin_hold
        cmp dword ptr [ebx + eax*4 + {hold_fired}], 0
        jne skip_device
        mov ecx, dword ptr [esp]
        sub ecx, dword ptr [ebx + eax*4 + {hold_since}]
        cmp ecx, {HOLD_MS}
        jb skip_device
    select_device:
        mov dword ptr [ebx + eax*4 + {hold_device}], edi
        mov dword ptr [ebx + eax*4 + {hold_fired}], 1
        mov eax, ebp
        jmp choice_done
    begin_hold:
        mov ecx, dword ptr [esp]
        mov dword ptr [ebx + eax*4 + {hold_since}], ecx
        mov dword ptr [ebx + eax*4 + {hold_fired}], 0
        mov dword ptr [ebx + eax*4 + {hold_device}], edi
        jmp skip_device
    clear_device:
        mov dword ptr [ebx + eax*4 + {hold_device}], 0
    skip_device:
        inc ebp
        cmp ebp, 11
        jb next_device
        jmp no_request

    clear_holds:
        xor eax, eax
        mov dword ptr [ebx + {hold_device}], eax
        mov dword ptr [ebx + {hold_device + 4}], eax
        mov dword ptr [ebx + {hold_device + 8}], eax
        mov dword ptr [ebx + {hold_device + 12}], eax
    no_request:
        mov eax, -1
    choice_done:
        add esp, 8
        pop ebp
        pop edi
        ret
    """

    # In co-op, resolve only the primary player's bound pad or keyboard.
    # The solo camera can still resolve an unbound pad on the normal roster.
    primary_input = f"""
        push edi
        push ebp
        mov edi, eax
        mov edx, dword ptr [esi + edi*4 + 0x448]
        call check_pad
        test eax, eax
        jnz primary_input_done
        cmp dword ptr [ebx + {driver}], esi
        je primary_keyboard
        xor ebp, ebp
    next_pad:
        mov edx, ebp
        call check_pad
        test eax, eax
        jz skip_pad
        push eax
        push ebp
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        mov edx, eax
        pop eax
        cmp edx, edi
        je primary_pad_found
        test edx, edx
        js primary_pad_found
    skip_pad:
        inc ebp
        cmp ebp, 11
        jb next_pad
    primary_keyboard:
        call {find_keyboard}
        jmp primary_input_done
    primary_pad_found:
        mov edx, ebp
    primary_input_done:
        pop ebp
        pop edi
        ret

    check_pad:
        cmp edx, 11
        jae no_pad
        mov eax, dword ptr [esi + edx*4 + 0x41c]
        test eax, eax
        jz no_pad
        lea ecx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], ecx
        jne no_pad
        cmp byte ptr [eax + 0x284], 0
        je no_pad
        mov ecx, dword ptr [eax + 0x280]
        cmp ecx, 4
        jae no_pad
        cmp dword ptr [ebx + {driver}], esi
        jne pad_done
        inc ecx
        cmp ecx, dword ptr [ebx + {pad_id}]
        jne pad_done
    no_pad:
        xor eax, eax
    pad_done:
        ret
    """

    # Confirm that the primary user is signed in so the native request uses
    # its guest path. EDX distinguishes an ordinary free pad from the one-pad
    # keyboard setup, which may have inherited the profile's default port.
    can_join_on_pad = f"""
        cmp eax, 11
        jae unavailable_pad
        mov ecx, dword ptr [ebx + {rva(PENDING_REQUEST_SERVICE)}]
        test ecx, ecx
        jz unavailable_pad
        mov edx, dword ptr [ecx + 0x28]
        test edx, edx
        js unavailable_pad
        mov edx, dword ptr [esi + eax*4 + 0x41c]
        test edx, edx
        jz unavailable_pad
        lea ecx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [edx], ecx
        jne unavailable_pad
        cmp byte ptr [edx + 0x284], 0
        je unavailable_pad
        cmp dword ptr [edx + 0x280], 4
        jae unavailable_pad
        push edi
        push ebp
        mov edi, edx
        mov ebp, eax
        push eax
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        test eax, eax
        jns check_keyboard_handoff
        mov ecx, dword ptr [ebx + {rva(PENDING_REQUEST_SERVICE)}]
        cmp dword ptr [ecx + 0x28], ebp
        je check_keyboard_handoff
        mov eax, edi
        xor edx, edx
        jmp availability_checked
    check_keyboard_handoff:
        call {code_rva + CHECK_KEYBOARD_HANDOFF}
    availability_checked:
        pop ebp
        pop edi
        ret
    unavailable_pad:
        xor eax, eax
        ret
    """

    # The sole controller can be assigned to the guest once keyboard input
    # has taken focus. No other local slot may own it or the keyboard.
    keyboard_handoff = f"""
        push eax
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz denied_owner
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae denied_owner
        pop edx
        test edx, edx
        js owner_allowed
        cmp eax, edx
        jne deny_handoff
    owner_allowed:
        push eax
        mov ecx, dword ptr [edi + 0x280]
        bt dword ptr [ebx + {raw_start}], ecx
        jc check_start_mode
        cmp byte ptr [ebx + {input_mode}], 0
        jmp input_checked
    check_start_mode:
        bt dword ptr [ebx + {keyboard_start}], ecx
        setnc al
        test al, al
    input_checked:
        jne denied_owner
        xor ecx, ecx
    check_roster:
        cmp ecx, ebp
        je next_port
        mov eax, dword ptr [esi + ecx*4 + 0x41c]
        test eax, eax
        jz next_port
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne next_port
        cmp byte ptr [eax + 0x284], 0
        jne denied_owner
    next_port:
        inc ecx
        cmp ecx, 11
        jb check_roster
        call {find_keyboard}
        test eax, eax
        jz denied_owner
        push edx
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        pop ecx
        test eax, eax
        js keyboard_available
        cmp eax, ecx
        jne deny_handoff
    keyboard_available:
        mov eax, edi
        mov edx, 1
        ret
    denied_owner:
        add esp, 4
    deny_handoff:
        xor eax, eax
        ret
    """

    keyboard = f"""
        mov eax, dword ptr [esi + 0x410]
        test eax, eax
        jz no_keyboard
        lea ecx, [ebx + {rva(KEYBOARD_DEVICE_VTABLE)}]
        cmp dword ptr [eax], ecx
        jne no_keyboard
        xor edx, edx
    next_index:
        cmp eax, dword ptr [esi + edx*4 + 0x41c]
        je keyboard_done
        inc edx
        cmp edx, 11
        jb next_index
    no_keyboard:
        xor eax, eax
        mov edx, -1
    keyboard_done:
        ret
    """

    handoff = f"""
        push edi
        cmp dword ptr [ebx + {driver}], 0
        jne handoff_refused
        mov ecx, eax
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae handoff_refused
        mov edi, eax
        mov eax, ebp
        call {free_pad}
        test eax, eax
        jz handoff_refused
        mov dword ptr [ebx + {shared_pad}], edx
        mov dword ptr [ebx + {return_pad}], 0
        mov dword ptr [ebx + {guest_slot}], 0
        mov eax, dword ptr [eax + 0x280]
        inc eax
        mov dword ptr [ebx + {pad_id}], eax
        mov dword ptr [ebx + {consumed}], eax
        mov dword ptr [ebx + {driver}], esi
        mov dword ptr [ebx + {primary}], edi
        mov dword ptr [ebx + {joined}], 0
        cmp dword ptr [ebx + {shared_pad}], 0
        je start_guest_request
        cmp dword ptr [esi + edi*4 + 0x448], ebp
        jne start_guest_request
        mov eax, dword ptr [esi + ebp*4 + 0x41c]
        mov dword ptr [ebx + {return_pad}], eax
        call {find_keyboard}
        push edx
        push edi
        mov ecx, esi
        call {rva(UNBIND_SLOT)}
        push edi
        mov ecx, esi
        call {rva(BIND_SLOT)}
    start_guest_request:
        call dword ptr [ebx + {tick}]
        mov dword ptr [ebx + {since}], eax
        call {primary_mode}
        mov eax, edi
        call {refresh_mappers}
        mov eax, 1
        jmp handoff_done
    handoff_refused:
        xor eax, eax
    handoff_done:
        pop edi
        ret
    """

    sample_start = f"""
        push ebx
        call {get_base}
        push dword ptr [esp + 12]
        push dword ptr [esp + 12]
        call {rva(XINPUT_GET_STATE)}
        mov ecx, dword ptr [esp + 8]
        cmp ecx, 4
        jae sample_done
        btr dword ptr [ebx + {raw_start}], ecx
        test eax, eax
        jnz start_released
        mov edx, dword ptr [esp + 12]
        test word ptr [edx + 4], {XINPUT_START_MASK}
        jz start_released
        bts dword ptr [ebx + {raw_start}], ecx
        bt dword ptr [ebx + {previous_start}], ecx
        jc sample_done
        btr dword ptr [ebx + {keyboard_start}], ecx
        cmp byte ptr [ebx + {input_mode}], 0
        jne sample_done
        bts dword ptr [ebx + {keyboard_start}], ecx
        jmp sample_done
    start_released:
        btr dword ptr [ebx + {keyboard_start}], ecx
    sample_done:
        pop ebx
        ret 8
    """

    # Stock mode detection samples the first roster device. During the
    # handoff only the primary player's pad can switch P1 to controller mode.
    update_mode = f"""
        mov eax, dword ptr [ebx + {primary}]
        call {find_primary}
        test eax, eax
        jz keyboard_mode
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne keyboard_mode
        mov edx, dword ptr [esi + 0xdc]
        or edx, dword ptr [esi + 0xe0]
        or dl, byte ptr [esi + 0xc5]
        or dl, byte ptr [esi + 0xc7]
        or dl, byte ptr [esi + 0xc9]
        jnz keyboard_mode
        xor edx, edx
    next_key:
        cmp byte ptr [esi + edx*2 + 9], 0
        jne keyboard_mode
        inc edx
        cmp edx, 0x69
        jb next_key
        cmp byte ptr [eax + 0x4ecc], 0
        je previous_mode
        mov al, 1
        jmp set_mode
    previous_mode:
        mov al, byte ptr [ebx + {input_mode}]
        jmp set_mode
    keyboard_mode:
        xor eax, eax
    set_mode:
        mov byte ptr [esi + 0x488], al
        ret
    """

    # Input is updated before action dispatch. Clear the consumed Start only
    # on a new physical press, after the original hold's release has passed.
    track = f"""
        push edi
        push ebp
        cmp dword ptr [ebx + {consumed}], 0
        je check_handoff
        mov eax, dword ptr [ebx + {pad_id}]
        cmp eax, dword ptr [ebx + {consumed}]
        jne clear_start
        dec eax
        bt dword ptr [ebx + {raw_start}], eax
        jnc check_handoff
        bt dword ptr [ebx + {previous_start}], eax
        jc check_handoff
    clear_start:
        mov dword ptr [ebx + {consumed}], 0

    check_handoff:
        cmp dword ptr [ebx + {driver}], 0
        je track_done
        cmp dword ptr [ebx + {driver}], esi
        jne forget_handoff
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz track_done
        cmp dword ptr [ecx + 0x9c], 2
        jb maybe_restore
        call {code_rva + PEER}
        cmp eax, 4
        jae track_done
        inc eax
        mov dword ptr [ebx + {guest_slot}], eax
        {record_guest}
        mov dword ptr [ebx + {joined}], 1
        jmp track_done
    maybe_restore:
        cmp dword ptr [ecx + 0x9c], 1
        jne track_done
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [ebx + {primary}]
        jne forget_handoff
        mov edi, eax
        cmp dword ptr [ebx + {joined}], 0
        jne restore_pad
        {wait_for_join}
    restore_pad:
        {clear_attempt}
        call {code_rva + RESTORE_HANDOFF_PAD}
        mov dword ptr [ebx + {driver}], 0
        mov al, byte ptr [ebx + {input_mode}]
        mov byte ptr [esi + 0x488], al
        mov eax, edi
        call {refresh_mappers}
        jmp track_done

    forget_handoff:
        mov dword ptr [ebx + {driver}], 0
        mov dword ptr [ebx + {shared_pad}], 0
    track_done:
        pop ebp
        pop edi
        ret
    """

    # Release a remaining binding only if it belongs to the guest that left.
    # Restore the keyboard player's old pad only if it is still the same pad.
    restore_handoff_pad = f"""
        call {code_rva + LOOKUP_JOIN_PAD}
        test eax, eax
        jz restore_done
        push ebp
        mov ebp, edx
        push eax
        push edx
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        test eax, eax
        js check_original_pad
        mov edx, dword ptr [ebx + {guest_slot}]
        dec edx
        cmp eax, edx
        jne release_lookup
        push eax
        mov ecx, esi
        call {rva(UNBIND_SLOT)}
    check_original_pad:
        mov eax, dword ptr [esp]
        cmp eax, dword ptr [ebx + {return_pad}]
        jne release_lookup
        call {find_keyboard}
        test eax, eax
        jz release_lookup
        cmp dword ptr [esi + edi*4 + 0x448], edx
        jne release_lookup
        push edi
        mov ecx, esi
        call {rva(UNBIND_SLOT)}
        push ebp
        push edi
        mov ecx, esi
        call {rva(BIND_SLOT)}
    release_lookup:
        add esp, 4
        pop ebp
    restore_done:
        mov dword ptr [ebx + {shared_pad}], 0
        mov dword ptr [ebx + {return_pad}], 0
        mov dword ptr [ebx + {guest_slot}], 0
        ret
    """

    # Refresh the front end's player mappers through its native slot setter.
    mappers = f"""
        push ebp
        push edi
        mov ebp, eax
        push eax
        mov ecx, esi
        call {code_rva + GET_SLOT}
        mov edi, eax
        test edi, edi
        jz mappers_done
        mov ecx, dword ptr [ebx + {rva(PLAYER_MAPPER_MANAGER)}]
        test ecx, ecx
        jz mappers_done
        push ebp
        call {rva(PLAYER_MAPPER_FOR_SLOT)}
        test eax, eax
        jz mappers_done
        cmp dword ptr [eax], ebp
        jne reset_mapper
        cmp dword ptr [eax + 4], edi
        je mappers_done
    reset_mapper:
        mov ecx, eax
        push 0
        push ebp
        call {rva(SET_MAPPER_SLOT)}
    mappers_done:
        pop edi
        pop ebp
        ret
    """

    # Action watchers may keep a controller pointer copied before drop-in.
    # The mapper's player index is still valid. Resolve it at evaluation.
    watcher_device = f"""
        test esi, esi
        jz use_cached_device
        mov edx, dword ptr [ebx + {driver}]
        test edx, edx
        jz use_cached_device
        cmp edx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        jne use_cached_device
        mov eax, dword ptr [esi]
        cmp eax, dword ptr [ebx + {primary}]
        je resolve_device
        call {code_rva + PEER}
        cmp eax, 4
        jae use_cached_device
        cmp eax, dword ptr [esi]
        jne use_cached_device
    resolve_device:
        push eax
        mov ecx, dword ptr [ebx + {driver}]
        call {code_rva + GET_SLOT}
        ret
    use_cached_device:
        xor eax, eax
        ret
    """

    def route_watcher(original):
        return f"""
            push ebx
            push esi
            push ecx
            mov esi, dword ptr [esp + 24]
            call {get_base}
            call {code_rva + WATCHER_DEVICE}
            pop ecx
            test eax, eax
            jz stock_watcher
            push eax
            push dword ptr [esi]
            mov eax, esp
            push eax
            push dword ptr [esp + 28]
            push dword ptr [esp + 28]
            call {rva(original)}
            add esp, 8
            pop esi
            pop ebx
            ret 12
        stock_watcher:
            pop esi
            pop ebx
            jmp {rva(original)}
        """

    # Win32 already reads the actual keyboard. Its additional keyboard device
    # is only needed as a slot device. Drop the legacy gamepad button and
    # trigger states from keymap.ini, keeping movement and mouse axes.
    update_keyboard = f"""
        push ebx
        push esi
        mov esi, ecx
        call {rva(KEYBOARD_UPDATE)}
        call {get_base}
        cmp byte ptr [ebx + {rva(GAME_USES_WIN32_CONTROLS)}], 0
        je keyboard_updated
        lea edx, [esi + 0xc]
        mov ecx, {CONTROLLER_BUTTON_COUNT}
    clear_button:
        mov word ptr [edx], 0
        add edx, 2
        dec ecx
        jnz clear_button
        mov dword ptr [esi + 0x78], 0
        mov dword ptr [esi + 0x7c], 0
    keyboard_updated:
        pop esi
        pop ebx
        ret
    """

    release = f"""
        cmp dword ptr [esp + 4], {START_BUTTON}
        jne stock_release
        push ebx
        call {get_base}
        mov eax, dword ptr [ecx + 0x280]
        inc eax
        cmp eax, dword ptr [ebx + {consumed}]
        pop ebx
        jne stock_release
        xor eax, eax
        ret 8
    stock_release:
        jmp {rva(PAD_RELEASED)}
    """
    pause = f"""
        push ebx
        push ecx
        call {get_base}
        cmp dword ptr [ebx + {driver}], 0
        je stock_pause
        call dword ptr [ebx + {tick}]
        sub eax, dword ptr [ebx + {since}]
        cmp eax, {PAUSE_GUARD_MS}
        jae stock_pause
        pop ecx
        pop ebx
        xor eax, eax
        ret 12
    stock_pause:
        pop ecx
        pop ebx
        jmp {rva(PAUSE_ACTION)}
    """
    # A stock drop-in can reach the remove-player handler without passing
    # through our handoff. Save the guest's physical pad before removal changes
    # the roster, and use the same return path as a tracked handoff.
    record_dropout = f"""
        cmp dword ptr [ebx + {driver}], 0
        jne dropout_recorded
        push edi
        mov edi, eax
        call {code_rva + PEER}
        cmp eax, 4
        jae dropout_done
        cmp eax, edi
        jne dropout_done
        mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test ecx, ecx
        jz dropout_done
        lea edx, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [ecx], edx
        jne dropout_done
        mov eax, dword ptr [ecx + edi*4 + 0x448]
        cmp eax, 11
        jae dropout_done
        mov edx, dword ptr [ecx + eax*4 + 0x41c]
        test edx, edx
        jz dropout_done
        lea eax, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [edx], eax
        jne dropout_done
        cmp byte ptr [edx + 0x284], 0
        je dropout_done
        mov edi, dword ptr [edx + 0x280]
        cmp edi, 4
        jae dropout_done
        inc edi
        push ecx
        mov ecx, dword ptr [ebx + {players}]
        call {rva(PRIMARY_PLAYER)}
        pop ecx
        cmp eax, 4
        jae dropout_done
        mov dword ptr [ebx + {pad_id}], edi
        mov dword ptr [ebx + {primary}], eax
        mov dword ptr [ebx + {driver}], ecx
        mov dword ptr [ebx + {joined}], 1
    dropout_done:
        pop edi
    dropout_recorded:
        ret
    """

    guest_dropout = f"""
        push ebx
        push ecx
        call {get_base}
        mov eax, dword ptr [esp + 12]
        call {code_rva + RECORD_GUEST_DROPOUT}
        pop ecx
        pop ebx
        jmp {rva(REMOVE_PLAYER_FROM_FRONTEND)}
    """

    # Guest dropout must not sign out the primary platform profile, even if a
    # hardware disconnect has already changed the driver's port mapping.
    dropout_profile = f"""
        push ebx
        call {get_base}
        cmp esi, 4
        jae stock_port
        cmp esi, dword ptr [ebx + {primary}]
        je stock_port
        cmp dword ptr [ebx + {driver}], 0
        je stock_port
        cmp ecx, dword ptr [ebx + {driver}]
        jne stock_port
        mov eax, -2
        pop ebx
        ret
    stock_port:
        pop ebx
        mov edx, dword ptr [ecx]
        push esi
        call dword ptr [edx + 0x90]
        ret
    """
    return (
        (REFRESH_PLAYER_MAPPERS, mappers), (WATCHER_DEVICE, watcher_device),
        (UPDATE_KEYBOARD, update_keyboard), (CHOOSE_PAD, choose),
        (CHECK_KEYBOARD_HANDOFF, keyboard_handoff),
        (FIND_PRIMARY_INPUT, primary_input), (FIND_KEYBOARD, keyboard), (FREE_JOIN_PAD, can_join_on_pad),
        (HANDOFF_PAD, handoff), (SAMPLE_PAD_START, sample_start), (UPDATE_PRIMARY_MODE, update_mode),
        (TRACK_HANDOFF, track), (RESTORE_HANDOFF_PAD, restore_handoff_pad), (MASK_START_RELEASE, release), (PAUSE_GUARD, pause),
        (DROPOUT_PROFILE_PORT, dropout_profile),
        (RECORD_GUEST_DROPOUT, record_dropout), (GUEST_DROPOUT, guest_dropout),
    ) + tuple((offset, route_watcher(original)) for _, original, offset in WATCHER_ROUTES)
