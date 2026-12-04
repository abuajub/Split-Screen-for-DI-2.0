"""Persist the Win32 language menu's selection and restore it before localization loads."""

from build_toybox_test import rva


SAVE_LANGUAGE = 0x7C80
LOAD_LANGUAGE = 0x7D40
LANGUAGE_VALUE_NAME = 0x7F00

STEAM_LANGUAGE = 0x485E70
SETTINGS_KEY = 0x187F618  # SOFTWARE\Avalanche Software\Settings
SUPPORTED_LANGUAGES = 0x1A5B17C  # six pairs of display name and language ID
STRING_DESTRUCTOR = 0x416C70
REG_CLOSE_KEY = 0x156F000
REG_SET_VALUE = 0x156F004
REG_CREATE_KEY = 0x156F008
REG_QUERY_VALUE = 0x156F00C
REG_OPEN_KEY = 0x156F010

LANGUAGE_CALLS = (
    (0xB52C8F, 0x425A70, SAVE_LANGUAGE),  # UI_ApplyLanguageChange writes its setting
    (0x108DCD7, STEAM_LANGUAGE, LOAD_LANGUAGE),  # startup chooses a locale before loading dictionaries
)


def language_hooks(code_rva, get_image_base):
    registry_value = code_rva + LANGUAGE_VALUE_NAME
    value_name = b"DI2SplitScreenLanguage\0"

    # The replaced call takes ownership of a four-byte game string argument.
    # Its Lua caller returns BL, so report whether the registry write succeeded.
    save_language = f"""
        push ebx
        push esi
        sub esp, 8
        mov esi, esp
        mov dword ptr [esi + 4], 0
        call {get_image_base}
        lea eax, [ebx + {rva(SETTINGS_KEY)}]
        push 0
        push esi
        push 0
        push 2
        push 0
        push 0
        push 0
        push eax
        push 0x80000001
        call dword ptr [ebx + {rva(REG_CREATE_KEY)}]
        test eax, eax
        jnz save_done
        mov eax, dword ptr [esi + 20]
        mov ecx, dword ptr [eax - 12]
        inc ecx
        lea edx, [ebx + {registry_value}]
        push ecx
        push eax
        push 1
        push 0
        push edx
        push dword ptr [esi]
        call dword ptr [ebx + {rva(REG_SET_VALUE)}]
        test eax, eax
        sete byte ptr [esi + 4]
        push dword ptr [esi]
        call dword ptr [ebx + {rva(REG_CLOSE_KEY)}]
    save_done:
        lea ecx, [esi + 20]
        call {rva(STRING_DESTRUCTOR)}
        mov al, byte ptr [esi + 4]
        add esp, 8
        pop esi
        pop ebx
        mov bl, al
        ret 4
    """

    # Keep Steam's language for missing, unreadable, or unsupported values.
    # Return one of the game's persistent locale ID strings to the startup caller.
    load_language = f"""
        push ebx
        push ebp
        push esi
        push edi
        push ecx
        sub esp, 44
        mov ebp, esp
        call {get_image_base}
        lea eax, [ebx + {rva(SETTINGS_KEY)}]
        push ebp
        push 1
        push 0
        push eax
        push 0x80000001
        call dword ptr [ebx + {rva(REG_OPEN_KEY)}]
        test eax, eax
        jnz use_steam
        mov dword ptr [ebp + 8], 32
        lea eax, [ebp + 8]
        push eax
        lea eax, [ebp + 12]
        push eax
        lea eax, [ebp + 4]
        push eax
        push 0
        lea eax, [ebx + {registry_value}]
        push eax
        push dword ptr [ebp]
        call dword ptr [ebx + {rva(REG_QUERY_VALUE)}]
        mov edi, eax
        push dword ptr [ebp]
        call dword ptr [ebx + {rva(REG_CLOSE_KEY)}]
        test edi, edi
        jnz use_steam
        cmp dword ptr [ebp + 4], 1
        jne use_steam
        xor edx, edx
    next_language:
        mov eax, dword ptr [ebx + edx * 8 + {rva(SUPPORTED_LANGUAGES + 4)}]
        mov ecx, dword ptr [eax - 12]
        inc ecx
        cmp ecx, dword ptr [ebp + 8]
        jne language_mismatch
        mov esi, eax
        lea edi, [ebp + 12]
        repe cmpsb
        je language_found
    language_mismatch:
        inc edx
        cmp edx, 6
        jb next_language
    use_steam:
        xor eax, eax
    language_found:
        add esp, 44
        pop ecx
        pop edi
        pop esi
        pop ebp
        pop ebx
        test eax, eax
        jz {rva(STEAM_LANGUAGE)}
        ret
    """
    return (
        (SAVE_LANGUAGE, save_language),
        (LOAD_LANGUAGE, load_language),
        (LANGUAGE_VALUE_NAME, ".byte " + ", ".join(str(byte) for byte in value_name)),
    )
