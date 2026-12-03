"""Use the native missing-figure flow and remember the guest's figure for the session."""

from build_toybox_test import GAME_PLAYERS, GET_IMAGE_BASE, PREPARE_FIGURE, PRIMARY_PLAYER, rva
from coop_camera import CAMERA_STATE_SIZE
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER, READER_SKU
from coop_menu_input import PAUSE_IN_BACKGROUND, READ_MENU_BUMPERS, RESUME_IN_BACKGROUND, USE_MOUSE_TOOL_WHEEL
from coop_player_slot import LUA_PUSH_INTEGER


PROXY_JOIN_PLAYERS = CAMERA_STATE_SIZE
SELECTED_FIGURE = PROXY_JOIN_PLAYERS + 4
BACKGROUND_PAUSE_DEPTH = SELECTED_FIGURE + 4
GUEST_JOIN_STATE_SIZE = BACKGROUND_PAUSE_DEPTH + 4

BEGIN_GUEST_JOIN = 0x5000
JOIN_AVATAR = 0x5100
READER_JOIN_COMMAND = 0x5200

PICK_AVATAR = 0xABA9E0
PICK_JOIN_AVATAR_RETURN = 0xAB6EE3
PROXY_AVATAR = 0x165D788
STRING_INIT = 0x416D50
PLAYER_PAUSED = 0x1A87608
AVATAR_READER = 0x19A293C
IS_FIGURE_VALID = 0xDAEF80
READER_RULES = 0x1A89B4C
USE_READER_RULES = 0x10CDF70

GUEST_JOIN_POINTERS = ((0x165D290, PICK_AVATAR, JOIN_AVATAR),)


def guest_join_hooks(code_rva, state_rva):
    proxy = state_rva + PROXY_JOIN_PLAYERS
    figure = state_rva + SELECTED_FIGURE
    base = code_rva + GET_IMAGE_BASE
    peer = code_rva + PEER
    prepare = code_rva + PREPARE_FIGURE

    # Reuse the collection's character validation before restoring a figure.
    # An unavailable figure follows the same warning path as a first join.
    begin = f"""
        mov dword ptr [ebx + {proxy}], eax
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
        push edx
        push 0
        push 0
        push dword ptr [ebx + {figure}]
        push 0
        call {rva(IS_FIGURE_VALID)}
        test al, al
        jz begin_done
        call {prepare}
        test eax, eax
        jz begin_done
        mov dword ptr [ebx + {proxy}], 0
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
