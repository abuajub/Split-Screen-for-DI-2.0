"""Native input and Virtual Reader hooks for the verified 2.0 executable."""

from build_toybox_test import (
    EVENT_BUS,
    GAME_PLAYERS,
    GATEWAY,
    GATEWAY_FIND_TAG,
    GATEWAY_REMOVE_TAG,
    GATEWAY_TAG_AT,
    GET_IMAGE_BASE,
    INPUT_DRIVER,
    PRIMARY_PLAYER,
    WINDOWS_INPUT_VTABLE,
    place_figure_asm,
    rva,
)

PEER = 0x900
PEER_MAPPER = 0x980
MOVEMENT = 0xA00
KEY_WATCHER = 0xA80
POINTER_WATCHER = 0xB00
MOVIE_INPUT = 0xB80
PEER_TAG = 0xC00
READER_SKU = 0xC80
READER_CHANGE = 0xD80
SWAP_FIGURE = 0x1000
AVATAR_INPUT = 0x1C00
KEY_PRESSED = 0x1CA0
KEY_RELEASED = 0x1CE0
KEY_DOWN = 0x1D20
MOUSE_TOGGLE = 0x1D60
BLOCK_KEYBOARD = 0xC0

PLAYER_OF_AVATAR = 0x109F5E0
KEYBOARD_MOVEMENT = 0xE15750
UPDATE_AVATAR_INPUT = 0xE5D410
KEY_EVALUATE = 0x12DD600
POINTER_EVALUATE = 0x12DD650
SEND_MOVIE_INPUT = 0x822020
CHANGE_AVATAR = 0xB63BE0
CURRENT_AVATAR_SKU = 0xB2F080
FIND_SKU_BY_NAME = 0x493130
LUA_GET_TOP = 0x469420
LUA_CHECK_PLAYER = 0x46B4A0
LUA_CHECK_STRING = 0x46B350
LUA_PUSH_NUMBER = 0x469B00
LUA_TO_BOOLEAN = 0xA9C640
TOGGLE_MOUSE_POINTER = 0xCE8B30

POINTERS = (
    (0x1727000, KEY_EVALUATE, KEY_WATCHER),
    (0x1727010, POINTER_EVALUATE, POINTER_WATCHER),
    (0xB6D1BB, CHANGE_AVATAR, READER_CHANGE),
    (0xB6D202, CURRENT_AVATAR_SKU, READER_SKU),
    (WINDOWS_INPUT_VTABLE + 0x38, 0x4A0580, KEY_PRESSED),
    (WINDOWS_INPUT_VTABLE + 0x40, 0x4A05B0, KEY_RELEASED),
    (WINDOWS_INPUT_VTABLE + 0x44, 0x4A1950, KEY_DOWN),
    (0x16929A0, TOGGLE_MOUSE_POINTER, MOUSE_TOGGLE),
)
CALLS = (
    (0xE5D42E, KEYBOARD_MOVEMENT, MOVEMENT),
    (0xE5FB00, UPDATE_AVATAR_INPUT, AVATAR_INPUT),
    (0x1241AEC, SEND_MOVIE_INPUT, MOVIE_INPUT),
    (0x1241B19, SEND_MOVIE_INPUT, MOVIE_INPUT),
)


def avatar_input_hooks(code_rva, state_rva, *, guard_guest_spawn=False):
    get_base = code_rva + GET_IMAGE_BASE
    block_keyboard = state_rva + BLOCK_KEYBOARD
    check_guest_spawn = ""
    if guard_guest_spawn:
        from coop_guest_join import IS_GUEST_SPAWNING
        check_guest_spawn = f"""
            mov edx, dword ptr [esi]
            call {code_rva + IS_GUEST_SPAWNING}
            test eax, eax
            jnz restore_input_scope
        """

    # Like 1.0, only hide global keyboard state for the duration of the
    # second avatar's input update. The native controller update still runs.
    avatar_input = f"""
        push ebx
        push esi
        push edi
        mov esi, ecx
        call {get_base}
        mov edi, dword ptr [ebx + {block_keyboard}]
        call {code_rva + PEER}
        cmp eax, 4
        jae update_avatar
        push eax
        push dword ptr [esi]
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PLAYER_OF_AVATAR)}
        pop edx
        cmp eax, edx
        jne update_avatar
        {check_guest_spawn}
        mov dword ptr [ebx + {block_keyboard}], 1
    update_avatar:
        mov ecx, esi
        push dword ptr [esp + 16]
        call {rva(UPDATE_AVATAR_INPUT)}
    restore_input_scope:
        mov dword ptr [ebx + {block_keyboard}], edi
        pop edi
        pop esi
        pop ebx
        ret 4
    """

    def key_query(original):
        return f"""
            push ebx
            call {get_base}
            cmp dword ptr [ebx + {block_keyboard}], 0
            pop ebx
            je stock_key
            xor eax, eax
            ret 4
        stock_key:
            jmp {rva(original)}
        """

    mouse_toggle = f"""
        push ebx
        push esi
        mov esi, ecx
        call {get_base}
        call {code_rva + PEER}
        cmp eax, 4
        jae toggle_stock
        mov ecx, dword ptr [esi + 0xc]
        test ecx, ecx
        jz toggle_stock
        mov ecx, dword ptr [ecx + 4]
        test ecx, ecx
        jz toggle_stock
        push eax
        push dword ptr [ecx + 4]
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PLAYER_OF_AVATAR)}
        pop edx
        cmp eax, edx
        jne toggle_stock
        pop esi
        pop ebx
        ret 12
    toggle_stock:
        mov ecx, esi
        pop esi
        pop ebx
        jmp {rva(TOGGLE_MOUSE_POINTER)}
    """

    return (
        (AVATAR_INPUT, avatar_input),
        (KEY_PRESSED, key_query(0x4A0580)),
        (KEY_RELEASED, key_query(0x4A05B0)),
        (KEY_DOWN, key_query(0x4A1950)),
        (MOUSE_TOGGLE, mouse_toggle),
    )


def collection_hooks(code_rva, state_rva, *, strict_slots=False, single_pad=False, remember_figure=False):
    get_base = code_rva + GET_IMAGE_BASE
    peer = code_rva + PEER
    peer_mapper = code_rva + PEER_MAPPER
    peer_tag = code_rva + PEER_TAG
    game_players = rva(GAME_PLAYERS)
    gateway = rva(GATEWAY)
    own_tag = state_rva + 8
    own_sku = state_rva + 12
    joined = state_rva + 20
    gateway_owner = state_rva + 24
    read_mapper_device = """
        mov eax, dword ptr [ecx + eax*4 + 0x448]
        cmp eax, 11
        jae other_mapper
        mov edx, dword ptr [ecx + eax*4 + 0x41c]
    """
    read_mapper_slot = ""
    if single_pad:
        from coop_single_pad import HANDOFF_DRIVER
        read_mapper_slot = f"""
            cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], ecx
            jne read_device
            cmp dword ptr [esi], eax
            jmp mapper_compared
        read_device:
        """
    validate_tag = "je tag_done"
    if strict_slots:
        from coop_player_slot import GET_SLOT
        read_mapper_device = f"""
            push eax
            call {code_rva + GET_SLOT}
            mov edx, eax
        """
        validate_tag = f"""
            jne skip_tag
            cmp dword ptr [eax + 0x150], 1000000
            jb skip_tag
            cmp dword ptr [eax + 0x150], 2000000
            jb tag_done
            jmp skip_tag
        """

    # GamePlayers has four records, each 0x48 bytes. Type 1 means a local player.
    find_peer = f"""
        push esi
        mov esi, dword ptr [ebx + {game_players}]
        test esi, esi
        jz no_peer
        cmp dword ptr [esi + 0x9c], 2
        jne no_peer
        cmp dword ptr [esi + 0xe8], 0
        je no_peer
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae no_peer
        mov edx, dword ptr [esi + 0xe8]
        xor ecx, ecx
    next_player:
        cmp eax, ecx
        je skip_player
        cmp dword ptr [edx + 0xc], 1
        je peer_found
    skip_player:
        add edx, 0x48
        inc ecx
        cmp ecx, 4
        jb next_player
    no_peer:
        mov eax, -1
        pop esi
        ret
    peer_found:
        mov eax, ecx
        pop esi
        ret
    """

    # In co-op two action mappers can cache the same old device pointer.
    # During a handoff, the mapper's logical slot identifies its owner.
    is_peer_mapper = f"""
        push esi
        mov esi, eax
        test esi, esi
        jz other_mapper
        call {peer}
        cmp eax, 4
        jae other_mapper
        mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test ecx, ecx
        jz other_mapper
        lea edx, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [ecx], edx
        jne other_mapper
        {read_mapper_slot}
        {read_mapper_device}
        test edx, edx
        jz other_mapper
        cmp dword ptr [esi + 4], edx
    mapper_compared:
        sete al
        movzx eax, al
        pop esi
        ret
    other_mapper:
        xor eax, eax
        pop esi
        ret
    """

    keyboard_movement = f"""
        push ebx
        push esi
        push edi
        mov esi, ecx
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_movement
        mov edi, eax
        push dword ptr [esi]
        mov ecx, dword ptr [ebx + {game_players}]
        call {rva(PLAYER_OF_AVATAR)}
        cmp edi, eax
        jne stock_movement
        pop edi
        pop esi
        pop ebx
        ret
    stock_movement:
        mov ecx, esi
        pop edi
        pop esi
        pop ebx
        jmp {rva(KEYBOARD_MOVEMENT)}
    """

    def watcher(original, valid):
        return f"""
            push ebx
            push ecx
            call {get_base}
            mov eax, dword ptr [ebx + {state_rva + BLOCK_KEYBOARD}]
            test eax, eax
            jnz watcher_checked
            mov eax, dword ptr [esp + 0x14]
            call {peer_mapper}
        watcher_checked:
            pop ecx
            pop ebx
            test eax, eax
            jz stock_watcher
            mov eax, dword ptr [esp + 4]
            mov byte ptr [eax], {valid}
            mov dword ptr [eax + 4], 0
            ret 12
        stock_watcher:
            jmp {rva(original)}
        """

    movie_input = f"""
        cmp byte ptr [esp + 0x0c], 0
        je send_input
        cmp byte ptr [esp + 0x14], 0
        je send_input
        push ebx
        push ecx
        call {get_base}
        call {peer}
        cmp eax, 4
        jae input_checked
        cmp eax, dword ptr [esp + 0x18]
        jne input_checked
        mov byte ptr [esp + 0x1c], 0
    input_checked:
        pop ecx
        pop ebx
    send_input:
        jmp {rva(SEND_MOVIE_INPUT)}
    """

    find_peer_tag = f"""
        push esi
        push edi
        mov esi, dword ptr [ebx + {gateway}]
        test esi, esi
        jz no_tag
        xor edi, edi
    next_tag:
        mov ecx, esi
        push edi
        call {rva(GATEWAY_TAG_AT)}
        cmp dword ptr [eax + 0x10], 9
        jne skip_tag
        cmp dword ptr [eax + 0x14], 1
        {validate_tag}
    skip_tag:
        inc edi
        cmp edi, 12
        jb next_tag
    no_tag:
        xor eax, eax
    tag_done:
        pop edi
        pop esi
        ret
    """

    # The existing Lua getter gains an optional player ID. Unmodified callers
    # retain the getter's original behaviour and calling convention.
    reader_sku = f"""
        push ebx
        push esi
        push edi
        push ecx
        mov esi, dword ptr [esp + 20]
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_sku
        mov edi, eax
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        test eax, eax
        jz stock_sku
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, edi
        jne stock_sku
        call {peer_tag}
        test eax, eax
        jz push_sku
        mov eax, dword ptr [eax + 0x150]
    push_sku:
        cvtsi2sd xmm0, eax
        sub esp, 8
        movsd qword ptr [esp], xmm0
        push esi
        call {rva(LUA_PUSH_NUMBER)}
        add esp, 12
        mov eax, 1
        pop ecx
        pop edi
        pop esi
        pop ebx
        ret 4
    stock_sku:
        pop ecx
        pop edi
        pop esi
        pop ebx
        jmp {rva(CURRENT_AVATAR_SKU)}
    """

    reader_change = f"""
        push ebx
        push esi
        push edi
        push ebp
        push ecx
        mov esi, dword ptr [esp + 24]
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_change
        mov edi, eax
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        mov ebp, eax
        cmp dword ptr [ebx + {gateway}], 0
        je check_owner
        push 0
        push 2
        push esi
        call {rva(LUA_CHECK_STRING)}
        add esp, 12
        push eax
        mov ecx, dword ptr [ebx + {gateway}]
        call {rva(FIND_SKU_BY_NAME)}
        test eax, eax
        jle check_owner
        cmp ebp, edi
        je change_peer

        mov ebp, eax
        call {peer_tag}
        test eax, eax
        jz stock_change
        cmp dword ptr [eax + 0x150], ebp
        je change_done
        jmp stock_change

    check_owner:
        cmp ebp, edi
        jne stock_change
        jmp change_done

    change_peer:
        push eax
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        cmp eax, 6
        jb no_revive_flag
        push 6
        push esi
        call {rva(LUA_TO_BOOLEAN)}
        add esp, 8
        mov edx, eax
        jmp swap_selected
    no_revive_flag:
        xor edx, edx
    swap_selected:
        pop eax
        call {code_rva + SWAP_FIGURE}
    change_done:
        xor eax, eax
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 4
    stock_change:
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        jmp {rva(CHANGE_AVATAR)}
    """

    record_selection = ""
    if remember_figure:
        from coop_guest_join import SELECTED_FIGURE
        record_selection = f"mov dword ptr [ebx + {state_rva + SELECTED_FIGURE}], edi"

    # Only replace a tag that this mod created. Reviving may reattach the
    # same figure. Restore the previous figure if adding the new tag fails.
    swap_figure = f"""
        push esi
        push edi
        push ebp
        mov edi, eax
        mov esi, dword ptr [ebx + {gateway}]
        cmp esi, dword ptr [ebx + {gateway_owner}]
        jne swap_done
        cmp dword ptr [ebx + {rva(EVENT_BUS)}], 0
        je swap_done
        mov ebp, dword ptr [ebx + {own_sku}]
        test edx, edx
        jnz verify_own_tag
        cmp edi, ebp
        je swap_done
    verify_own_tag:
        call {peer_tag}
        test eax, eax
        jz swap_done
        cmp eax, dword ptr [ebx + {own_tag}]
        jne swap_done
        cmp dword ptr [eax + 0x150], ebp
        jne swap_done
        cmp edi, ebp
        je remove_own_tag
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jnz swap_done
    remove_own_tag:
        push 0
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_REMOVE_TAG)}
        push 0
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jnz swap_done
        mov dword ptr [ebx + {own_tag}], 0
        call place_replacement
        test eax, eax
        jnz swap_done
        mov edi, ebp
        call place_replacement
    swap_done:
        pop ebp
        pop edi
        pop esi
        ret

    place_replacement:
        {place_figure_asm(state_rva)}
        {record_selection}
        mov dword ptr [ebx + {joined}], 1
        mov eax, 1
        ret
    figure_unavailable:
        xor eax, eax
        ret
    """

    return (
        (PEER, find_peer),
        (PEER_MAPPER, is_peer_mapper),
        (MOVEMENT, keyboard_movement),
        (KEY_WATCHER, watcher(KEY_EVALUATE, 0)),
        (POINTER_WATCHER, watcher(POINTER_EVALUATE, 1)),
        (MOVIE_INPUT, movie_input),
        (PEER_TAG, find_peer_tag),
        (READER_SKU, reader_sku),
        (READER_CHANGE, reader_change),
        (SWAP_FIGURE, swap_figure),
    )
