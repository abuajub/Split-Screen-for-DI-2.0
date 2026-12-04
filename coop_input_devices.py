"""Keep player 2's XInput device separate from the keyboard/mouse device."""

from build_toybox_test import GET_IMAGE_BASE, WINDOWS_INPUT_VTABLE, XINPUT_DEVICE_VTABLE, rva
from coop_collection_native import PEER

DEVICE_UPDATE = 0x1200
WINDOWS_INPUT_UPDATE = 0x4A1990
KEYBOARD_DEVICE_VTABLE = 0x15BEE6C
DEVICE_POINTER = (0x15BEBB8, WINDOWS_INPUT_UPDATE, DEVICE_UPDATE)


def device_hook(code_rva, state_rva, *, strict_slots=False, single_pad=False, editor_mouse=False):
    # Original initialization 0x4a3fd0 links each pad's +0x240 to the
    # KeyControllerInputDriver. Button and axis readers follow that pointer
    # even when a mapper uses an XInput pad. Keep the exact links we clear.
    detached = state_rva + 28
    keyboard = state_rva + 32
    flags = state_rva + 36
    owner = state_rva + 40
    update_editor_input = ""
    if editor_mouse:
        from coop_menu_input import EDITOR_MOUSE_INPUT
        update_editor_input = f"call {code_rva + EDITOR_MOUSE_INPUT}"
    repair = ""
    track_handoff = ""
    pending_handoff = ""
    reset_start = ""
    sync_handoff = ""
    find = f"""
        call {code_rva + PEER}
        cmp eax, 4
        jae check_previous
        mov eax, dword ptr [esi + eax*4 + 0x448]
        cmp eax, 11
        jae check_previous
        mov eax, dword ptr [esi + eax*4 + 0x41c]
        test eax, eax
        jz check_previous
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne check_previous
        cmp byte ptr [eax + 0x284], 0
        je check_previous
    """
    if strict_slots:
        from coop_player_slot import FIND_JOIN_PAD, REPAIR_SLOT, TRACK_COSTUME
        if single_pad:
            from coop_single_pad import (
                ASSIGN_PRIMARY_INPUT, HANDOFF_DRIVER, HANDOFF_PRIMARY, PREVIOUS_START, PRIMARY_INPUT_MODE,
                RAW_START, REFRESH_PLAYER_MAPPERS, TRACK_HANDOFF, UPDATE_PRIMARY_MODE,
            )
            reset_start = f"""
                mov eax, dword ptr [ebx + {state_rva + RAW_START}]
                mov dword ptr [ebx + {state_rva + PREVIOUS_START}], eax
                mov dword ptr [ebx + {state_rva + RAW_START}], 0
                mov al, byte ptr [esi + 0x488]
                mov byte ptr [ebx + {state_rva + PRIMARY_INPUT_MODE}], al
            """
            track_handoff = f"call {code_rva + TRACK_HANDOFF}"
            pending_handoff = f"""
                cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], esi
                je find_reserved_pad
            """
            sync_handoff = f"""
                cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], esi
                jne handoff_synced
                call {code_rva + UPDATE_PRIMARY_MODE}
                call {code_rva + ASSIGN_PRIMARY_INPUT}
                mov eax, dword ptr [ebx + {state_rva + HANDOFF_PRIMARY}]
                call {code_rva + REFRESH_PLAYER_MAPPERS}
                call {code_rva + PEER}
                cmp eax, 4
                jae handoff_synced
                call {code_rva + REFRESH_PLAYER_MAPPERS}
            handoff_synced:
            """
        repair = f"""
            {track_handoff}
            mov ecx, esi
            call {code_rva + REPAIR_SLOT}
            call {code_rva + TRACK_COSTUME}
        """
        find = f"""
            {pending_handoff}
            call {code_rva + PEER}
            cmp eax, 4
            jae check_previous
        find_reserved_pad:
            call {code_rva + FIND_JOIN_PAD}
            test eax, eax
            jz check_previous
        """
    after_input_update = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov esi, ecx
        call {code_rva + GET_IMAGE_BASE}
        {reset_start}
        call {rva(WINDOWS_INPUT_UPDATE)}
        push eax

        lea eax, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [esi], eax
        jne input_done
        {update_editor_input}
        {repair}
        xor edi, edi
        mov ebp, dword ptr [esi + 0x410]
        test ebp, ebp
        jz check_previous
        lea edx, [ebx + {rva(KEYBOARD_DEVICE_VTABLE)}]
        cmp dword ptr [ebp], edx
        jne no_keyboard
        {find}
        mov edi, eax
        jmp check_previous

    no_keyboard:
        xor ebp, ebp
    check_previous:
        mov eax, dword ptr [ebx + {detached}]
        test eax, eax
        jz detach_current
        cmp esi, dword ptr [ebx + {owner}]
        jne clear_tracking
        cmp ebp, dword ptr [ebx + {keyboard}]
        jne clear_tracking
        cmp eax, edi
        je detach_current

        xor ecx, ecx
    find_old_pad:
        cmp dword ptr [esi + ecx*4 + 0x41c], eax
        je restore_old_pad
        inc ecx
        cmp ecx, 11
        jb find_old_pad
        jmp clear_tracking

    restore_old_pad:
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne clear_tracking
        mov ecx, dword ptr [ebx + {flags}]
        test ecx, 1
        jz restore_keyboard
        cmp dword ptr [eax + 0x240], 0
        jne restore_keyboard
        mov dword ptr [eax + 0x240], ebp
    restore_keyboard:
        test ecx, 2
        jz clear_tracking
        cmp dword ptr [ebp + 0x240], 0
        jne clear_tracking
        mov dword ptr [ebp + 0x240], eax

    clear_tracking:
        mov dword ptr [ebx + {detached}], 0
        mov dword ptr [ebx + {flags}], 0

    detach_current:
        test edi, edi
        jz input_done
        xor ecx, ecx
        cmp dword ptr [edi + 0x240], ebp
        jne check_reverse
        mov dword ptr [edi + 0x240], 0
        or ecx, 1
    check_reverse:
        cmp dword ptr [ebp + 0x240], edi
        jne record_links
        mov dword ptr [ebp + 0x240], 0
        or ecx, 2
    record_links:
        test ecx, ecx
        jz input_done
        mov dword ptr [ebx + {detached}], edi
        mov dword ptr [ebx + {keyboard}], ebp
        mov dword ptr [ebx + {owner}], esi
        or dword ptr [ebx + {flags}], ecx

    input_done:
        {sync_handoff}
        pop eax
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret
    """
    return DEVICE_UPDATE, after_input_update
