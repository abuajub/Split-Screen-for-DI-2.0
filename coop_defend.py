"""Keep the Defend or Die build phase and readiness check with the first local player."""

from build_toybox_test import GAME_PLAYERS, GET_IMAGE_BASE, PRIMARY_PLAYER, WORLD_PROPERTY_BOOL, ZONE_MANAGER, rva
from coop_arenas_discs import IS_DEFENSE
from coop_camera import IS_DUNGEON_HUB as IS_METAGAME_HUB
from coop_menu_input import COMPARE_STRINGS


OPEN_SCRIPTED_RIBBON = 0x95A0
DEFEND_LOCAL_HOST = 0x9630
KEEP_GUEST_VISIBLE = 0x9710
SKIP_READY_SCREEN = 0x9760
UPDATE_LOCAL_READY = 0x97B0

OPEN_RIBBON = 0xB53E60
WORLD_PROPERTY_STRING = 0x10B4C30
PLAYSET_FILTER = 0x15DDCD0  # UIPlaysetFilter
ASGARD_FILTER = 0x166ABE8  # Asgard
STITCH_FILTER = 0x16A5134  # Stitch
GUI_NODE_OPEN_RIBBON = 0xFB40FA
GUI_NODE_CONTINUE = 0xFB4169
SET_PLAYER_SPECTATOR = 0x10B1790
SHOW_READY_SCREEN = 0xDFEA00
UPDATE_LOBBY = 0xE048F0
RESET_LOBBY = 0xDDE4C0
SIGNAL_LOBBY_READY = 0xDD1580
BUILD_ECONOMY = 0x1A5FCCC
RELEASE_BUILD_SPECTATORS = 0xD37360
END_BUILD_SPECTATOR_PHASE = 0xD373A0

DEFEND_CALLS = (
    (0xDA4D97, OPEN_RIBBON, OPEN_SCRIPTED_RIBBON),  # Tutorial ribbon broadcast.
    (0xDA4DE7, OPEN_RIBBON, OPEN_SCRIPTED_RIBBON),  # Broadcast with layout override.
    (GUI_NODE_OPEN_RIBBON, OPEN_RIBBON, OPEN_SCRIPTED_RIBBON),
    (0xD228A3, SET_PLAYER_SPECTATOR, KEEP_GUEST_VISIBLE),  # Build spectator phase.
    (0xD228CF, SET_PLAYER_SPECTATOR, KEEP_GUEST_VISIBLE),  # Item selection spectator phase.
    (0xE04A7A, SHOW_READY_SCREEN, SKIP_READY_SCREEN),
    (0xE06E97, SHOW_READY_SCREEN, SKIP_READY_SCREEN),
)

LOBBY_PROLOGUE = bytes.fromhex("83ec08538bd9")
DEFEND_INLINE_CALLS = ((UPDATE_LOBBY, LOBBY_PROLOGUE, UPDATE_LOCAL_READY),)


def defend_hooks(code_rva):
    base = code_rva + GET_IMAGE_BASE
    get_host = code_rva + DEFEND_LOCAL_HOST

    # Return the primary player's slot for a local pair on an Asgard or Stitch level.
    defend_local_host = f"""
        push esi
        mov esi, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test esi, esi
        jz outside_defend_level
        cmp dword ptr [esi + 0x98], 2
        jne outside_defend_level
        cmp dword ptr [esi + 0x9c], 2
        jne outside_defend_level
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        test ecx, ecx
        jz outside_defend_level
        mov eax, dword ptr [ecx + 0x168]
        test eax, eax
        jz outside_defend_level
        push eax
        push 0
        push 0
        push eax
        lea eax, [ebx + {rva(IS_DEFENSE)}]
        push eax
        call {rva(WORLD_PROPERTY_BOOL)}
        pop edx
        test al, al
        jz outside_defend_level
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        push edx
        push 0
        push 0
        push edx
        lea eax, [ebx + {rva(IS_METAGAME_HUB)}]
        push eax
        call {rva(WORLD_PROPERTY_BOOL)}
        pop edx
        test al, al
        jnz outside_defend_level
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        push 0
        push 0
        push edx
        lea eax, [ebx + {rva(PLAYSET_FILTER)}]
        push eax
        call {rva(WORLD_PROPERTY_STRING)}
        test eax, eax
        jz outside_defend_level
        lea edx, [ebx + {rva(ASGARD_FILTER)}]
        push edx
        push eax
        call {rva(COMPARE_STRINGS)}
        test eax, eax
        jz filter_checked
        lea edx, [ebx + {rva(STITCH_FILTER)}]
        mov dword ptr [esp + 4], edx
        call {rva(COMPARE_STRINGS)}
    filter_checked:
        add esp, 8
        test eax, eax
        jne outside_defend_level
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae outside_defend_level
        pop esi
        ret
    outside_defend_level:
        mov eax, -1
        pop esi
        ret
    """

    # A skipped level-script node still follows its normal completion path.
    open_scripted_ribbon = f"""
        push ebx
        push ecx
        call {base}
        call {get_host}
        cmp eax, -1
        je open_ribbon
        cmp eax, dword ptr [esp + 12]
        je open_ribbon
        lea eax, [ebx + {rva(GUI_NODE_OPEN_RIBBON + 5)}]
        cmp dword ptr [esp + 8], eax
        pop ecx
        pop ebx
        je continue_gui_node
        mov eax, -1
        ret 4
    continue_gui_node:
        add esp, 8
        jmp {rva(GUI_NODE_CONTINUE)}
    open_ribbon:
        pop ecx
        pop ebx
        jmp {rva(OPEN_RIBBON)}
    """

    # The economy toy normally swaps the other player to a ghost avatar.
    keep_guest_visible = f"""
        push ebx
        push ecx
        call {base}
        call {get_host}
        cmp eax, -1
        je stock_spectator
        cmp eax, dword ptr [esp + 12]
        je stock_spectator
        pop ecx
        pop ebx
        ret 8
    stock_spectator:
        pop ecx
        pop ebx
        jmp {rva(SET_PLAYER_SPECTATOR)}
    """

    skip_ready_screen = f"""
        push ebx
        push ecx
        call {base}
        call {get_host}
        pop ecx
        pop ebx
        cmp eax, -1
        je stock_screen
        ret 4
    stock_screen:
        jmp {rva(SHOW_READY_SCREEN)}
    """

    # Stock sends LobbyToyReady from the screen's exit callback. Finish the
    # same lobby from its update once the primary player's ready bit is set.
    update_local_ready = f"""
        add esp, 4
        cmp dword ptr [ecx + 0x24], 1
        jne stock_update
        push ebx
        push esi
        mov esi, ecx
        call {base}
        call {get_host}
        cmp eax, -1
        je restore_stock_update
        cmp byte ptr [esi + 0x20], 0
        jne local_update_done
        cmp dword ptr [esi + eax*4 + 0x28], 1
        jne local_update_done
        mov byte ptr [esi + 0x20], 1
        mov byte ptr [esi + 0x22], 0
        mov ecx, dword ptr [ebx + {rva(BUILD_ECONOMY)}]
        test ecx, ecx
        jz finish_lobby
        call {rva(RELEASE_BUILD_SPECTATORS)}
        mov ecx, dword ptr [ebx + {rva(BUILD_ECONOMY)}]
        call {rva(END_BUILD_SPECTATOR_PHASE)}
    finish_lobby:
        mov ecx, esi
        call {rva(RESET_LOBBY)}
        mov ecx, esi
        pop esi
        pop ebx
        jmp {rva(SIGNAL_LOBBY_READY)}
    local_update_done:
        pop esi
        pop ebx
        ret
    restore_stock_update:
        mov ecx, esi
        pop esi
        pop ebx
    stock_update:
        sub esp, 8
        push ebx
        mov ebx, ecx
        jmp {rva(UPDATE_LOBBY + len(LOBBY_PROLOGUE))}
    """

    return (
        (OPEN_SCRIPTED_RIBBON, open_scripted_ribbon),
        (DEFEND_LOCAL_HOST, defend_local_host),
        (KEEP_GUEST_VISIBLE, keep_guest_visible),
        (SKIP_READY_SCREEN, skip_ready_screen),
        (UPDATE_LOCAL_READY, update_local_ready),
    )
