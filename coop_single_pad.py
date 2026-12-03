"""The 1.0 mod's Start hold, adapted to the 2.0 input driver."""

from build_toybox_test import (
    CHECK_WORLD, GAME_PLAYERS, GET_IMAGE_BASE, GET_TICK_COUNT_IAT, PRIMARY_PLAYER,
    XINPUT_DEVICE_VTABLE, rva,
)
from coop_player_slot import BIND_SLOT, FIND_JOIN_PAD, KEYBOARD_DEVICE_VTABLE, PAD_ID, SLOT_FOR_DEVICE, UNBIND_SLOT

SOLO_REQUEST = 72
SOLO_DRIVER = 76
SOLO_PRIMARY = 80
SOLO_BEFORE = 84
SOLO_SINCE = 88
SOLO_JOINED = 92
CONSUMED_START = 96
HOLD_DEVICE = 0x90
HOLD_SINCE = 0xA0
HOLD_FIRED = 0xB0

CHOOSE_PAD = 0x2000
FIND_KEYBOARD = 0x2200
HANDOFF_PAD = 0x2300
TRACK_SOLO = 0x2500
MASK_START_RELEASE = 0x2700
PAUSE_GUARD = 0x2780

PAD_RELEASED = 0x49EF00
PAUSE_ACTION = 0xCEF100
XINPUT_GET_STATE = 0x1034EB6
XINPUT_STATE_SIZE = 16
XINPUT_START_MASK = 0x0010
START_BUTTON = 13
HOLD_MS = 1000
JOIN_TIMEOUT_MS = 15000
PAUSE_GUARD_MS = 300
SINGLE_PAD_POINTERS = (
    (0x15BF1D8, PAD_RELEASED, MASK_START_RELEASE),
    (0x1692990, PAUSE_ACTION, PAUSE_GUARD),
)


def single_pad_hooks(code_rva, state_rva):
    hold_device = state_rva + HOLD_DEVICE
    hold_since = state_rva + HOLD_SINCE
    hold_fired = state_rva + HOLD_FIRED
    request = state_rva + SOLO_REQUEST
    driver = state_rva + SOLO_DRIVER
    primary = state_rva + SOLO_PRIMARY
    before = state_rva + SOLO_BEFORE
    since = state_rva + SOLO_SINCE
    joined = state_rva + SOLO_JOINED
    consumed = state_rva + CONSUMED_START
    pad_id = state_rva + PAD_ID
    tick = rva(GET_TICK_COUNT_IAT)
    find_keyboard = code_rva + FIND_KEYBOARD
    find_pad = code_rva + FIND_JOIN_PAD
    get_base = code_rva + GET_IMAGE_BASE
    players = rva(GAME_PLAYERS)

    # The game filters and synthesizes its own Start state when changing input
    # modes. Read the same XInput source as its Windows driver so those changes
    # cannot restart the hold or mistake a synthetic press for a local guest.
    choose = f"""
        push edi
        push ebp
        sub esp, {16 + XINPUT_STATE_SIZE}
        mov dword ptr [ebx + {request}], 0
        cmp dword ptr [ebx + {driver}], 0
        jne clear_holds
        call {code_rva + CHECK_WORLD}
        test eax, eax
        jz clear_holds
        mov ecx, eax
        call {rva(PRIMARY_PLAYER)}
        mov dword ptr [esp], eax
        call dword ptr [ebx + {tick}]
        mov dword ptr [esp + 4], eax
        mov dword ptr [esp + 8], 0
        mov dword ptr [esp + 12], 0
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
        inc dword ptr [esp + 8]
        mov eax, dword ptr [edi + 0x280]
        cmp eax, 4
        jae skip_device
        push eax
        lea ecx, [esp + 20]
        push ecx
        push eax
        call {rva(XINPUT_GET_STATE)}
        test eax, eax
        pop eax
        jnz clear_device
        test word ptr [esp + 20], {XINPUT_START_MASK}
        jz clear_device
        push eax
        push ebp
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        mov edx, eax
        pop eax
        test edx, edx
        js eligible_device
        cmp edx, dword ptr [esp]
        jne clear_device
    eligible_device:
        cmp dword ptr [ebx + eax*4 + {hold_device}], edi
        jne begin_hold
        cmp dword ptr [ebx + eax*4 + {hold_fired}], 0
        jne skip_device
        cmp dword ptr [esp + 12], 0
        jne skip_device
        mov ecx, dword ptr [esp + 4]
        sub ecx, dword ptr [ebx + eax*4 + {hold_since}]
        cmp ecx, {HOLD_MS}
        jb skip_device
        mov dword ptr [ebx + eax*4 + {hold_fired}], 1
        lea ecx, [ebp + 1]
        mov dword ptr [esp + 12], ecx
        test edx, edx
        js skip_device
        mov dword ptr [ebx + {request}], 1
        jmp skip_device
    begin_hold:
        mov ecx, dword ptr [esp + 4]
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
        mov eax, dword ptr [esp + 12]
        test eax, eax
        jz no_request
        cmp dword ptr [esp + 8], 1
        jne chosen
        mov dword ptr [ebx + {request}], 1
    chosen:
        dec eax
        jmp choice_done

    clear_holds:
        xor eax, eax
        mov dword ptr [ebx + {hold_device}], eax
        mov dword ptr [ebx + {hold_device + 4}], eax
        mov dword ptr [ebx + {hold_device + 8}], eax
        mov dword ptr [ebx + {hold_device + 12}], eax
    no_request:
        mov eax, -1
    choice_done:
        add esp, {16 + XINPUT_STATE_SIZE}
        pop ebp
        pop edi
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

    # The previous explicit P1 binding is either absent, the selected pad,
    # or the keyboard. Leave an unfamiliar binding to the game.
    handoff = f"""
        push edi
        push esi
        mov ecx, eax
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae handoff_refused
        mov edi, eax
        mov ecx, esi
        push ebp
        call {rva(SLOT_FOR_DEVICE)}
        cmp eax, edi
        je selected_pad_ready
        test eax, eax
        jns handoff_refused
    selected_pad_ready:
        call {find_keyboard}
        test eax, eax
        jz handoff_refused
        push edx
        mov ecx, esi
        push edx
        call {rva(SLOT_FOR_DEVICE)}
        cmp eax, edi
        je keyboard_available
        test eax, eax
        jns discard_index
    keyboard_available:
        mov eax, dword ptr [esi + edi*4 + 0x448]
        xor edx, edx
        cmp eax, -1
        je record_handoff
        mov edx, 1
        cmp eax, ebp
        je record_handoff
        mov edx, 2
        cmp eax, dword ptr [esp]
        jne discard_index
    record_handoff:
        mov dword ptr [ebx + {driver}], esi
        mov dword ptr [ebx + {primary}], edi
        mov dword ptr [ebx + {before}], edx
        mov dword ptr [ebx + {joined}], 0
        mov eax, dword ptr [ebx + {pad_id}]
        mov dword ptr [ebx + {consumed}], eax
        call dword ptr [ebx + {tick}]
        mov dword ptr [ebx + {since}], eax
        cmp dword ptr [ebx + {before}], 2
        je handoff_ready
        mov ecx, esi
        push edi
        call {rva(UNBIND_SLOT)}
        push dword ptr [esp]
        push edi
        mov ecx, esi
        call {rva(BIND_SLOT)}
    handoff_ready:
        add esp, 4
        mov eax, 1
        jmp handoff_done
    discard_index:
        add esp, 4
    handoff_refused:
        xor eax, eax
    handoff_done:
        pop esi
        pop edi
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
        call {find_pad}
        test eax, eax
        jz clear_start
        cmp byte ptr [eax + 0x26], 0
        jne check_handoff
        cmp byte ptr [eax + 0x27], 1
        jne check_handoff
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
        call dword ptr [ebx + {tick}]
        sub eax, dword ptr [ebx + {since}]
        cmp eax, {JOIN_TIMEOUT_MS}
        jb track_done
    restore_pad:
        mov dword ptr [ebx + {driver}], 0
        call {find_pad}
        mov ebp, edx
        test eax, eax
        jz restore_primary
        mov ecx, esi
        push ebp
        call {rva(SLOT_FOR_DEVICE)}
        cmp eax, 4
        jae restore_primary
        cmp eax, edi
        je restore_primary
        push eax
        mov ecx, esi
        call {rva(UNBIND_SLOT)}

    restore_primary:
        cmp dword ptr [ebx + {before}], 2
        je track_done
        cmp dword ptr [ebx + {before}], 1
        jne check_primary_slot
        test ebp, ebp
        js track_done
    check_primary_slot:
        call {find_keyboard}
        cmp dword ptr [esi + edi*4 + 0x448], edx
        jne track_done
        mov ecx, esi
        push edi
        call {rva(UNBIND_SLOT)}
        cmp dword ptr [ebx + {before}], 1
        jne track_done
        mov ecx, esi
        push ebp
        push edi
        call {rva(BIND_SLOT)}
        jmp track_done

    forget_handoff:
        mov dword ptr [ebx + {driver}], 0
    track_done:
        pop ebp
        pop edi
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
    return (
        (CHOOSE_PAD, choose), (FIND_KEYBOARD, keyboard), (HANDOFF_PAD, handoff),
        (TRACK_SOLO, track), (MASK_START_RELEASE, release), (PAUSE_GUARD, pause),
    )
