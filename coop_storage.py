"""Keep co-op storage tied to the signed-in host and guard menu input during screen transitions."""

from build_toybox_test import (
    GAME_PLAYERS, GET_IMAGE_BASE, INPUT_DRIVER, IS_FRONTEND_WORLD, PENDING_REQUEST_SERVICE, PRIMARY_PLAYER, rva,
)
from coop_single_pad import HANDOFF_DRIVER

LOCAL_STORAGE_HOST = 0x9400
STORAGE_PROFILE = 0x9480
STORAGE_HOST = 0x94E0
QUEUE_MENU_BUTTON = 0x9520
PROGRESSION_PROFILE_PLAYER = 0x9540

PROFILE_FOR_PLAYER = 0x10CCAC0
PLAYER_FOR_PROFILE = 0x10CCA90
NETWORK_HOST = 0x109A670
FIND_MENU_BUTTON = 0x111B0E0

STORAGE_CALLS = (
    (0xDB9778, PROFILE_FOR_PLAYER, STORAGE_PROFILE),
    (0xDC1674, PROFILE_FOR_PLAYER, STORAGE_PROFILE),
    (0x10E08C4, PROFILE_FOR_PLAYER, STORAGE_PROFILE),  # save, load, and saved-game list
    (0x10E5F05, PROFILE_FOR_PLAYER, STORAGE_PROFILE),  # SaveLoad_CanSave
    (0x10E645A, PROFILE_FOR_PLAYER, STORAGE_PROFILE),  # local save permissions
    (0x10E643C, NETWORK_HOST, STORAGE_HOST),
    (0x10FAD1A, PLAYER_FOR_PROFILE, PROGRESSION_PROFILE_PLAYER),  # Save profile progression.
    (0x12D8B8A, PLAYER_FOR_PROFILE, PROGRESSION_PROFILE_PLAYER),  # Restore profile unlocks.
    (0x4A2FE1, FIND_MENU_BUTTON, QUEUE_MENU_BUTTON),
)


def storage_hooks(code_rva, state_rva):
    get_base = code_rva + GET_IMAGE_BASE
    get_host = code_rva + LOCAL_STORAGE_HOST
    local_host = f"""
        call {rva(IS_FRONTEND_WORLD)}
        test al, al
        jnz stock_session
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz stock_session
        mov eax, dword ptr [ecx + 0x9c]
        dec eax
        cmp eax, 1
        ja stock_session
        inc eax
        cmp eax, dword ptr [ecx + 0x98]
        jne stock_session
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae stock_session
        ret
    stock_session:
        mov eax, -1
        ret
    """

    # Win32 allocates one signed-in profile. The driver binding may now point
    # at a different device, or at the original host's device from P2's slot.
    # Keep disk permissions on the host without changing the input mappings.
    profile = f"""
        push ebx
        call {get_base}
        call {get_host}
        cmp eax, -1
        je stock_profile
        cmp eax, dword ptr [esp + 8]
        jne no_profile
        mov edx, dword ptr [ebx + {rva(PENDING_REQUEST_SERVICE)}]
        test edx, edx
        jz no_profile
        cmp dword ptr [edx + 0x28], -1
        je no_profile
        xor eax, eax
        pop ebx
        ret
    no_profile:
        mov eax, -1
        pop ebx
        ret
    stock_profile:
        pop ebx
        jmp {rva(PROFILE_FOR_PLAYER)}
    """

    host = f"""
        push ebx
        push ecx
        call {get_base}
        call {get_host}
        pop ecx
        pop ebx
        cmp eax, -1
        je stock_host
        ret
    stock_host:
        jmp {rva(NETWORK_HOST)}
    """

    # The autosave and lock loader use the inverse mapping. The signed-in
    # profile's port follows the controller to P2 during a handoff, but its
    # progression must still be read from and restored to the host's slot.
    progression_player = f"""
        cmp dword ptr [esp + 4], 0
        jne stock_player
        push ebx
        call {get_base}
        mov eax, dword ptr [ebx + {state_rva + HANDOFF_DRIVER}]
        test eax, eax
        jz restore_register
        cmp eax, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        jne restore_register
        mov edx, dword ptr [ebx + {rva(PENDING_REQUEST_SERVICE)}]
        test edx, edx
        jz restore_register
        cmp dword ptr [edx + 0x28], -1
        je restore_register
        call {get_host}
        cmp eax, -1
        je restore_register
        pop ebx
        ret
    restore_register:
        pop ebx
    stock_player:
        jmp {rva(PLAYER_FOR_PROFILE)}
    """

    # UI_ButtonQueue can fire as a Flash menu opens or closes. An empty
    # action table has no buckets, so the native lookup would divide by zero.
    queue_button = f"""
        cmp dword ptr [ecx + 0x1c], 0
        je no_button
        jmp {rva(FIND_MENU_BUTTON)}
    no_button:
        xor eax, eax
        ret 4
    """
    return (
        (LOCAL_STORAGE_HOST, local_host),
        (STORAGE_PROFILE, profile),
        (STORAGE_HOST, host),
        (QUEUE_MENU_BUTTON, queue_button),
        (PROGRESSION_PROFILE_PLAYER, progression_player),
    )
