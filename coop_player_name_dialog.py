"""The Gold Edition's Win32 keyboard binding is a stub. Use a standard edit dialog."""

import struct

from build_toybox_test import rva


OPEN_NAME_DIALOG = 0x8600
NAME_DIALOG_PROC = 0x8700
NAME_DIALOG_API_STRINGS = 0x8960
NAME_DIALOG_TEMPLATES = 0x8A00

USER32_APIS = (
    "DialogBoxIndirectParamW", "GetActiveWindow", "SendDlgItemMessageW",
    "SetDlgItemTextW", "GetDlgItemTextW", "EndDialog", "SetWindowLongW", "GetWindowLongW",
)
DIALOG_STATE_SIZE = len(USER32_APIS) * 4
GET_MODULE_HANDLE = 0x156F16C
GET_PROC_ADDRESS = 0x156F2B4
MULTIBYTE_TO_WIDE_CHAR = 0x156F17C
WIDE_CHAR_TO_MULTIBYTE = 0x156F29C
NAME_CONTROL = 100
DIALOG_USER_DATA = 8  # DWLP_USER on Win32.

BUTTON_TEXT = (
    ("Player Name", "Save", "Cancel"),
    ("Nom du joueur", "Enregistrer", "Annuler"),
    ("Spielername", "Speichern", "Abbrechen"),
    ("Nombre del jugador", "Guardar", "Cancelar"),
    ("Nome do jogador", "Salvar", "Cancelar"),
    ("Имя игрока", "Сохранить", "Отмена"),
)


def dialog_template(title, save, cancel):
    def wide(text):
        return (text + "\0").encode("utf-16le")

    # DLGTEMPLATE with a centered title, an edit control and standard OK/Cancel IDs.
    data = bytearray(struct.pack("<IIHhhhhHH", 0x80C808C0, 0, 3, 0, 0, 208, 58, 0, 0))
    data += wide(title) + struct.pack("<H", 9) + wide("Segoe UI")
    for control in (
        (0x50810080, 8, 8, 192, 14, NAME_CONTROL, 0x81, ""),
        (0x50010001, 82, 33, 56, 14, 1, 0x80, save),
        (0x50010000, 144, 33, 56, 14, 2, 0x80, cancel),
    ):
        style, x, y, width, height, identifier, kind, label = control
        data.extend(bytes(-len(data) % 4))
        data += struct.pack("<IIhhhhHHH", style, 0, x, y, width, height, identifier, 0xFFFF, kind)
        data += wide(label) + struct.pack("<H", 0)
    return bytes(data)


def name_dialog_hooks(code_rva, get_image_base, state, max_name, name_buffer, load_name, save_name, player_count):
    templates = bytearray()
    template_addresses = []
    for player in range(1, player_count + 1):
        for title, save, cancel in BUTTON_TEXT:
            templates.extend(bytes(-len(templates) % 4))
            template_addresses.append(code_rva + NAME_DIALOG_TEMPLATES + len(templates))
            templates += dialog_template(f"{title} {player}", save, cancel)
    user32_module = b"user32.dll\0"
    api_strings = bytearray(user32_module)
    api_offsets = {}
    for index, name in enumerate(USER32_APIS):
        api_offsets[name] = state + index * 4
        api_strings += name.encode("ascii") + b"\0"

    user32_string = code_rva + NAME_DIALOG_API_STRINGS
    output_size = (max_name + 1) * 2
    # The switch table stores RVAs so the dialog templates remain ASLR-safe.
    template_table = ".long " + ", ".join(str(address) for address in template_addresses)
    template_table_rva = code_rva + NAME_DIALOG_TEMPLATES + (len(templates) + 3) // 4 * 4
    templates.extend(bytes(-len(templates) % 4))

    open_dialog = f"""
        push esi
        push edi
        push ebp
        push edx
        lea edi, [eax - 1]
        cmp edi, {len(BUTTON_TEXT)}
        jb find_template
        xor edi, edi
    find_template:
        imul eax, edx, {len(BUTTON_TEXT)}
        add edi, eax
        lea eax, [ebx + {user32_string}]
        push eax
        call dword ptr [ebx + {rva(GET_MODULE_HANDLE)}]
        test eax, eax
        jz dialog_failed
        mov esi, eax
        push edi
        lea edi, [ebx + {user32_string + len(user32_module)}]
        xor ebp, ebp
    next_api:
        push edi
        push esi
        call dword ptr [ebx + {rva(GET_PROC_ADDRESS)}]
        test eax, eax
        jz api_failed
        mov dword ptr [ebx + ebp * 4 + {state}], eax
    next_api_char:
        inc edi
        cmp byte ptr [edi - 1], 0
        jne next_api_char
        inc ebp
        cmp ebp, {len(USER32_APIS)}
        jb next_api
        pop edi
        mov edi, dword ptr [ebx + edi * 4 + {template_table_rva}]
        add edi, ebx
        call dword ptr [ebx + {api_offsets['GetActiveWindow']}]
        mov esi, eax
        push 0
        call dword ptr [ebx + {rva(GET_MODULE_HANDLE)}]
        lea edx, [ebx + {code_rva + NAME_DIALOG_PROC}]
        push dword ptr [esp]
        push edx
        push esi
        push edi
        push eax
        call dword ptr [ebx + {api_offsets['DialogBoxIndirectParamW']}]
        jmp dialog_done
    api_failed:
        pop edi
    dialog_failed:
        mov eax, -1
    dialog_done:
        add esp, 4
        pop ebp
        pop edi
        pop esi
        ret
    """

    # DLGPROC owns only the two buffers below. Windows edits the text as UTF-16;
    # the game setting and roster use UTF-8.
    dialog_proc = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov eax, dword ptr [esp + 24]
        mov esi, dword ptr [esp + 20]
        call {get_image_base}
        cmp eax, 0x110
        je init_dialog
        cmp eax, 0x10
        je cancel_dialog
        cmp eax, 0x111
        jne not_handled
        movzx eax, word ptr [esp + 28]
        cmp eax, 2
        je cancel_dialog
        cmp eax, 1
        jne not_handled
        sub esp, {output_size + name_buffer}
        mov edi, esp
        push {max_name + 1}
        push edi
        push {NAME_CONTROL}
        push esi
        call dword ptr [ebx + {api_offsets['GetDlgItemTextW']}]
        test eax, eax
        jz invalid_input
    trim_right:
        cmp word ptr [edi + eax * 2 - 2], 0x20
        jne end_trim_right
        dec eax
        jnz trim_right
        jmp invalid_input
    end_trim_right:
        mov word ptr [edi + eax * 2], 0
        mov edx, edi
    trim_left:
        cmp word ptr [edx], 0x20
        jne convert_input
        add edx, 2
        jmp trim_left
    convert_input:
        lea ebp, [edi + {output_size}]
        push 0
        push 0
        push {name_buffer}
        push ebp
        push -1
        push edx
        push 0x80
        push 65001
        call dword ptr [ebx + {rva(WIDE_CHAR_TO_MULTIBYTE)}]
        push eax
        push {DIALOG_USER_DATA}
        push esi
        call dword ptr [ebx + {api_offsets['GetWindowLongW']}]
        mov edx, eax
        pop ecx
        dec edx
        cmp edx, {player_count}
        jae invalid_input
        mov eax, ebp
        call {save_name}
        test eax, eax
        jnz finish_save
    invalid_input:
        mov eax, -2
    finish_save:
        add esp, {output_size + name_buffer}
        jmp end_dialog
    init_dialog:
        mov ebp, dword ptr [esp + 32]
        lea eax, [ebp + 1]
        push eax
        push {DIALOG_USER_DATA}
        push esi
        call dword ptr [ebx + {api_offsets['SetWindowLongW']}]
        push 0
        push {max_name}
        push 0xc5
        push {NAME_CONTROL}
        push esi
        call dword ptr [ebx + {api_offsets['SendDlgItemMessageW']}]
        mov eax, ebp
        call {load_name}
        test eax, eax
        jz handled
        sub esp, {output_size}
        mov edi, esp
        push {max_name + 1}
        push edi
        push -1
        push eax
        push 8
        push 65001
        call dword ptr [ebx + {rva(MULTIBYTE_TO_WIDE_CHAR)}]
        test eax, eax
        jz finish_init
        push edi
        push {NAME_CONTROL}
        push esi
        call dword ptr [ebx + {api_offsets['SetDlgItemTextW']}]
    finish_init:
        add esp, {output_size}
        jmp handled
    cancel_dialog:
        xor eax, eax
    end_dialog:
        push eax
        push esi
        call dword ptr [ebx + {api_offsets['EndDialog']}]
    handled:
        mov eax, 1
        jmp dialog_return
    not_handled:
        xor eax, eax
    dialog_return:
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 16
    """

    return (
        (OPEN_NAME_DIALOG, open_dialog),
        (NAME_DIALOG_PROC, dialog_proc),
        (NAME_DIALOG_API_STRINGS, ".byte " + ", ".join(str(byte) for byte in api_strings)),
        (NAME_DIALOG_TEMPLATES, ".byte " + ", ".join(str(byte) for byte in templates) + "\n" + template_table),
    )
