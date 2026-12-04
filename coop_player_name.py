"""Expose persistent, local display names for the two Win32 players."""

from build_toybox_test import GAME_PLAYERS, PRIMARY_PLAYER, rva
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER
from coop_language import REG_CLOSE_KEY, REG_CREATE_KEY, REG_OPEN_KEY, REG_QUERY_VALUE, REG_SET_VALUE, SETTINGS_KEY
from coop_player_name_dialog import DIALOG_STATE_SIZE, OPEN_NAME_DIALOG, name_dialog_hooks
from coop_player_slot import LUA_PUSH_INTEGER

REGISTER_NAME = 0x8000
NAME_SETTING = 0x8080
LOAD_NAME = 0x8160
SAVE_NAME = 0x8260
VALID_NAME = 0x8340
NAME_RECORD = 0x8400
NAMETAG = 0x8440
ROSTER_NAME = 0x84A0
NAME_STRINGS = 0x84E0
NAME_FOR_PLAYER = 0x8540

MAX_NAME = 24  # Same limit as the keyboard, in UTF-16 code units.
NAME_BUFFER = MAX_NAME * 4 + 1
NAME_STATE_SIZE = 1 + NAME_BUFFER  # Registry-read flag and NUL-terminated UTF-8.
PLAYER_COUNT = 2
PLAYER_NAME_STATE_SIZE = PLAYER_COUNT * NAME_STATE_SIZE + DIALOG_STATE_SIZE

LUA_SET_TABLE = 0x469FE0
LUA_PUSH_CLOSURE = 0x469C20
LUA_PUSH_STRING = 0x469B80
TRANSLATE_GAMERTAG = 0x6D7330
ASSIGN_STRING = 0x418D50
MULTIBYTE_TO_WIDE_CHAR = 0x156F17C

PLAYER_NAME_CALLS = (
    (0xB67046, LUA_SET_TABLE, REGISTER_NAME),  # Immediately after UI_GetGamerTag registration.
    (0xB4471F, TRANSLATE_GAMERTAG, NAMETAG),  # UI_GetGamerTag.
    (0xB5E511, TRANSLATE_GAMERTAG, ROSTER_NAME),  # UI_GetUsernames.
)


def player_name_hooks(code_rva, get_image_base, state, *, with_collection):
    api_name = b"SplitScreen_PlayerName\0"
    value_name = b"DI2SplitScreenPlayerName\0"
    guest_value_name = b"DI2SplitScreenGuestName\0"
    special_chars = b"<>&@#|,\x7f\0"
    api_string = code_rva + NAME_STRINGS
    value_string = api_string + len(api_name)
    guest_value_string = value_string + len(value_name)
    reserved = guest_value_string + len(guest_value_name)

    # EAX is the zero-based local player index. Return the cache record in EDX
    # and its registry value name in ECX. Keep the existing key for player 1.
    name_record = f"""
        imul edx, eax, {NAME_STATE_SIZE}
        lea edx, [ebx + edx + {state}]
        lea ecx, [ebx + {value_string}]
        test eax, eax
        jz record_found
        lea ecx, [ebx + {guest_value_string}]
    record_found:
        ret
    """

    # Finish the game's own registration before adding our Lua function to the same table.
    register = f"""
        push ebx
        push esi
        push edi
        mov esi, dword ptr [esp + 16]
        mov edi, dword ptr [esp + 20]
        push edi
        push esi
        call {rva(LUA_SET_TABLE)}
        add esp, 8
        call {get_image_base}
        lea eax, [ebx + {api_string}]
        push eax
        push esi
        call {rva(LUA_PUSH_STRING)}
        lea eax, [ebx + {code_rva + NAME_SETTING}]
        push 0
        push eax
        push esi
        call {rva(LUA_PUSH_CLOSURE)}
        push edi
        push esi
        call {rva(LUA_SET_TABLE)}
        add esp, 28
        pop edi
        pop esi
        pop ebx
        ret
    """

    # Zero or no language reads the alias. A language index opens the editor.
    # The optional second argument identifies the local player, defaulting to 1.
    setting = f"""
        push ebx
        push esi
        push edi
        mov esi, dword ptr [esp + 16]
        call {get_image_base}
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        xor edi, edi
        test eax, eax
        jz read_name
        cmp eax, 2
        jb read_language
        push 2
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        dec eax
        cmp eax, {PLAYER_COUNT}
        jae invalid_player
        mov edi, eax
    read_language:
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        test eax, eax
        jnz change_name
    read_name:
        mov eax, edi
        call {code_rva + LOAD_NAME}
    push_name:
        push eax
        push esi
        call {rva(LUA_PUSH_STRING)}
        jmp setting_done
    change_name:
        mov edx, edi
        call {code_rva + OPEN_NAME_DIALOG}
        push eax
        push esi
        call {rva(LUA_PUSH_INTEGER)}
    setting_done:
        add esp, 8
        pop edi
        pop esi
        pop ebx
        mov eax, 1
        ret
    invalid_player:
        xor eax, eax
        jmp push_name
    """

    # Keeping the name as REG_BINARY preserves UTF-8 across Windows code pages.
    # The cache is populated on first access, or immediately after a successful write.
    load = f"""
        call {code_rva + NAME_RECORD}
        push esi
        mov esi, edx
        cmp byte ptr [esi], 0
        jne cached_name
        mov byte ptr [esi], 1
        push edi
        push ebp
        mov ebp, ecx
        sub esp, 12
        mov edi, esp
        lea eax, [ebx + {rva(SETTINGS_KEY)}]
        push edi
        push 1
        push 0
        push eax
        push 0x80000001
        call dword ptr [ebx + {rva(REG_OPEN_KEY)}]
        test eax, eax
        jnz load_done
        mov dword ptr [edi + 8], {NAME_BUFFER}
        lea eax, [edi + 8]
        push eax
        lea eax, [esi + 1]
        push eax
        lea eax, [edi + 4]
        push eax
        push 0
        push ebp
        push dword ptr [edi]
        call dword ptr [ebx + {rva(REG_QUERY_VALUE)}]
        push eax
        push dword ptr [edi]
        call dword ptr [ebx + {rva(REG_CLOSE_KEY)}]
        pop eax
        test eax, eax
        jnz clear_name
        cmp dword ptr [edi + 4], 3
        jne clear_name
        lea eax, [esi + 1]
        mov ecx, dword ptr [edi + 8]
        call {code_rva + VALID_NAME}
        test eax, eax
        jnz load_done
    clear_name:
        mov byte ptr [esi + 1], 0
    load_done:
        add esp, 12
        pop ebp
        pop edi
    cached_name:
        xor eax, eax
        cmp byte ptr [esi + 1], 0
        je load_return
        lea eax, [esi + 1]
    load_return:
        pop esi
        ret
    """

    save = f"""
        push esi
        push edi
        push ebp
        sub esp, 16
        mov esi, eax
        mov ebp, ecx
        mov edi, esp
        mov eax, edx
        call {code_rva + NAME_RECORD}
        mov dword ptr [edi + 8], edx
        mov dword ptr [edi + 12], ecx
        mov eax, esi
        mov ecx, ebp
        call {code_rva + VALID_NAME}
        test eax, eax
        jz save_done
        lea eax, [ebx + {rva(SETTINGS_KEY)}]
        push 0
        push edi
        push 0
        push 2
        push 0
        push 0
        push 0
        push eax
        push 0x80000001
        call dword ptr [ebx + {rva(REG_CREATE_KEY)}]
        test eax, eax
        jnz save_failed
        push ebp
        push esi
        push 3
        push 0
        push dword ptr [edi + 12]
        push dword ptr [edi]
        call dword ptr [ebx + {rva(REG_SET_VALUE)}]
        mov dword ptr [edi + 4], eax
        push dword ptr [edi]
        call dword ptr [ebx + {rva(REG_CLOSE_KEY)}]
        cmp dword ptr [edi + 4], 0
        jne save_failed
        mov edi, dword ptr [edi + 8]
        inc edi
        mov ecx, ebp
        rep movsb
        mov edx, dword ptr [esp + 8]
        mov byte ptr [edx], 1
        mov eax, 1
        jmp save_done
    save_failed:
        mov eax, -1
    save_done:
        add esp, 16
        pop ebp
        pop edi
        pop esi
        ret
    """

    # Keep delimiters and markup out of names since the roster and Scaleform
    # use those characters. Check registry values and input the same way.
    validate = f"""
        push esi
        push edi
        cmp ecx, 2
        jb invalid_name
        cmp ecx, {NAME_BUFFER}
        ja invalid_name
        dec ecx
        cmp byte ptr [eax + ecx], 0
        jne invalid_name
        cmp byte ptr [eax], 0x20
        je invalid_name
        cmp byte ptr [eax + ecx - 1], 0x20
        je invalid_name
        xor esi, esi
    scan_byte:
        mov dl, byte ptr [eax + esi]
        cmp dl, 0x20
        jb invalid_name
        lea edi, [ebx + {reserved}]
    scan_reserved:
        cmp dl, byte ptr [edi]
        je invalid_name
        inc edi
        cmp byte ptr [edi], 0
        jne scan_reserved
        inc esi
        cmp esi, ecx
        jb scan_byte
        push 0
        push 0
        push ecx
        push eax
        push 8
        push 65001
        call dword ptr [ebx + {rva(MULTIBYTE_TO_WIDE_CHAR)}]
        cmp eax, {MAX_NAME}
        jbe validation_done
    invalid_name:
        xor eax, eax
    validation_done:
        pop edi
        pop esi
        ret
    """

    guest_name = f"""
        call {code_rva + PEER}
        cmp eax, esi
        jne no_alias
        cmp eax, 4
        jae no_alias
        mov eax, 1
        jmp read_alias
    """ if with_collection else "jmp no_alias"

    name_for_player = f"""
        push ebx
        push esi
        mov esi, eax
        call {get_image_base}
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test ecx, ecx
        jz no_alias
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae no_alias
        cmp eax, esi
        je primary_alias
        {guest_name}
    primary_alias:
        xor eax, eax
    read_alias:
        call {code_rva + LOAD_NAME}
        jmp return_alias
    no_alias:
        xor eax, eax
    return_alias:
        pop esi
        pop ebx
        ret
    """

    # The old localization path widens single bytes. Assign the UTF-8 name to
    # the output game string directly, before the stock screen formats it.
    use_name = f"""
        call {code_rva + NAME_FOR_PLAYER}
        test eax, eax
        jz original_name
        mov ecx, dword ptr [esp + 4]
        push eax
        call {rva(ASSIGN_STRING)}
        ret
    original_name:
        jmp {rva(TRANSLATE_GAMERTAG)}
    """
    nametag = f"""
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        {use_name}
    """
    roster = "mov eax, ebp\n" + use_name
    strings = ".byte " + ", ".join(str(byte) for byte in api_name + value_name + guest_value_name + special_chars)

    return (
        (REGISTER_NAME, register), (NAME_SETTING, setting), (LOAD_NAME, load),
        (SAVE_NAME, save), (VALID_NAME, validate), (NAME_RECORD, name_record), (NAME_FOR_PLAYER, name_for_player),
        (NAMETAG, nametag), (ROSTER_NAME, roster), (NAME_STRINGS, strings),
    ) + name_dialog_hooks(
        code_rva, get_image_base, state + PLAYER_COUNT * NAME_STATE_SIZE, MAX_NAME, NAME_BUFFER,
        code_rva + LOAD_NAME, code_rva + SAVE_NAME, PLAYER_COUNT,
    )
