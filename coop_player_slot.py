"""Keep the joining XInput pad exclusive and equip player 2's costume disc."""

from build_toybox_test import (
    EVENT_BUS, GAME_PLAYERS, GATEWAY, GATEWAY_ADD_TAG, GATEWAY_FIND_TAG, GATEWAY_REMOVE_TAG,
    GET_IMAGE_BASE, PRIMARY_PLAYER, XINPUT_DEVICE_VTABLE, rva,
)
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER, PEER_TAG

PAD_ID = 44
COSTUME_ID = 48
COSTUME_TAG = 52
COSTUME_GATEWAY = 56
EMPTY_DEVICE = 0x100
STATE_SIZE = EMPTY_DEVICE + 0x248

FIND_JOIN_PAD = 0x1400
REPAIR_SLOT = 0x1490
GET_SLOT = 0x1600
GET_COSTUME = 0x1750
SET_COSTUME = 0x1850
TRACK_COSTUME = 0x1A00
REMOVE_COSTUME = 0x1A80
ADD_COSTUME = 0x1B30

GET_DEVICE_FOR_SLOT = 0x4A0190
BIND_SLOT = 0x4A1E30
UNBIND_SLOT = 0x4A1E80
SLOT_FOR_DEVICE = 0x4A0450
INIT_DEVICE = 0x4A0680
EMPTY_DEVICE_VTABLE = 0x15BEC74
KEYBOARD_DEVICE_VTABLE = 0x15BEE6C
GET_ROUND_COIN = 0xB2F100
SET_ROUND_COINS = 0xB5FDE0
LUA_PUSH_INTEGER = 0x469B20

FIRST_COSTUME = 3000182
LAST_COSTUME = 3000193
SLOT_POINTER = (0x15BEC28, GET_DEVICE_FOR_SLOT, GET_SLOT)
COSTUME_POINTERS = (
    (0xB6D314, SET_ROUND_COINS, SET_COSTUME),
    (0xB6D35A, GET_ROUND_COIN, GET_COSTUME),
)


def remember_xinput_device(state_rva):
    # The driver passes +0x280 directly as dwUserIndex to XInputGetState.
    # Store the ID rather than the position in the engine's device array.
    return f"""
        mov edx, dword ptr [esi + ebp*4 + 0x41c]
        mov edx, dword ptr [edx + 0x280]
        inc edx
        mov dword ptr [ebx + {state_rva + PAD_ID}], edx
    """


def slot_hooks(code_rva, state_rva, *, single_pad=False):
    get_base = code_rva + GET_IMAGE_BASE
    peer = code_rva + PEER
    peer_tag = code_rva + PEER_TAG
    find_pad = code_rva + FIND_JOIN_PAD
    pad_id = state_rva + PAD_ID
    empty = state_rva + EMPTY_DEVICE
    costume = state_rva + COSTUME_ID
    tag = state_rva + COSTUME_TAG
    tag_gateway = state_rva + COSTUME_GATEWAY
    gateway = rva(GATEWAY)
    event_bus = rva(EVENT_BUS)
    primary_input = ""
    if single_pad:
        from coop_single_pad import FIND_KEYBOARD, FIND_PRIMARY_INPUT, HANDOFF_DRIVER, HANDOFF_PRIMARY
        primary_input = f"""
            cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], esi
            jne check_regular_slots
            cmp dword ptr [ebx + {state_rva + HANDOFF_PRIMARY}], ebp
            jne check_regular_slots
            cmp byte ptr [esi + 0x488], 0
            jne primary_pad_mode
            call {code_rva + FIND_KEYBOARD}
            test eax, eax
            jnz slot_done
        primary_pad_mode:
            mov eax, ebp
            call {code_rva + FIND_PRIMARY_INPUT}
            test eax, eax
            jz use_neutral
            jmp slot_done
        check_regular_slots:
        """

    # ESI is the system input driver. EAX returns the XInput object and
    # EDX its current roster index. Neither a keyboard nor another pad can
    # satisfy this lookup.
    find_joining_pad = f"""
        mov ecx, dword ptr [ebx + {pad_id}]
        dec ecx
        cmp ecx, 4
        jae no_pad
        xor edx, edx
    next_pad:
        mov eax, dword ptr [esi + edx*4 + 0x41c]
        test eax, eax
        jz skip_pad
        push ecx
        lea ecx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], ecx
        pop ecx
        jne skip_pad
        cmp dword ptr [eax + 0x280], ecx
        jne skip_pad
        cmp byte ptr [eax + 0x284], 0
        jne pad_found
    skip_pad:
        inc edx
        cmp edx, 11
        jb next_pad
    no_pad:
        xor eax, eax
        mov edx, -1
    pad_found:
        ret
    """

    repair_binding = f"""
        push esi
        push edi
        push ebp
        mov esi, ecx
        call {peer}
        cmp eax, 4
        jae repair_done
        mov edi, eax
        call {find_pad}
        test eax, eax
        jz repair_done
        cmp dword ptr [esi + edi*4 + 0x448], edx
        je repair_done
        mov ebp, edx
        mov ecx, esi
        push ebp
        call {rva(SLOT_FOR_DEVICE)}
        test eax, eax
        jns shared_slot
    bind_peer:
        mov ecx, esi
        push edi
        call {rva(UNBIND_SLOT)}
        mov ecx, esi
        push ebp
        push edi
        call {rva(BIND_SLOT)}
        jmp repair_done

    shared_slot:
        push eax
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        pop edx
        cmp eax, edx
        jne repair_done

        push eax
        xor ecx, ecx
    find_primary_pad:
        cmp ecx, ebp
        je skip_primary_pad
        mov edx, dword ptr [esi + ecx*4 + 0x41c]
        test edx, edx
        jz skip_primary_pad
        lea eax, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [edx], eax
        jne skip_primary_pad
        cmp byte ptr [edx + 0x284], 0
        je skip_primary_pad
        push ecx
        push ecx
        mov ecx, esi
        call {rva(SLOT_FOR_DEVICE)}
        pop ecx
        cmp eax, edi
        je primary_pad_found
        test eax, eax
        js primary_pad_found
    skip_primary_pad:
        inc ecx
        cmp ecx, 11
        jb find_primary_pad
        mov ecx, -1
    primary_pad_found:
        push ecx
        mov ecx, esi
        push edi
        call {rva(UNBIND_SLOT)}
        mov eax, dword ptr [esp + 4]
        mov ecx, esi
        push eax
        call {rva(UNBIND_SLOT)}
        pop edx
        pop eax
        test edx, edx
        js bind_peer
        push edx
        push eax
        mov ecx, esi
        call {rva(BIND_SLOT)}
        jmp bind_peer
    repair_done:
        pop ebp
        pop edi
        pop esi
        ret
    """

    device_for_slot = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov esi, ecx
        mov ebp, dword ptr [esp + 20]
        call {get_base}
        {primary_input}
        cmp dword ptr [ebx + {pad_id}], 0
        je stock_slot
        call {peer}
        cmp eax, 4
        jae stock_slot
        cmp eax, ebp
        jne other_slot
        call {find_pad}
        test eax, eax
        jnz slot_done

    use_neutral:
        lea edi, [ebx + {empty}]
        cmp dword ptr [edi], 0
        jne neutral_ready
        mov ecx, edi
        call {rva(INIT_DEVICE)}
        lea eax, [ebx + {rva(EMPTY_DEVICE_VTABLE)}]
        mov dword ptr [edi], eax
    neutral_ready:
        mov eax, edi
        jmp slot_done

    other_slot:
        call {find_pad}
        test eax, eax
        jz stock_slot
        mov edi, eax
        mov ecx, esi
        push ebp
        call {rva(GET_DEVICE_FOR_SLOT)}
        cmp eax, edi
        jne slot_done
        cmp ebp, 4
        jae slot_done

        xor edx, edx
    another_pad:
        mov eax, dword ptr [esi + edx*4 + 0x41c]
        test eax, eax
        jz another_index
        cmp eax, edi
        je another_index
        lea ecx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], ecx
        jne another_index
        cmp byte ptr [eax + 0x284], 0
        jne slot_done
    another_index:
        inc edx
        cmp edx, 11
        jb another_pad
        mov eax, dword ptr [esi + 0x410]
        test eax, eax
        jnz slot_done
        jmp use_neutral

    stock_slot:
        mov ecx, esi
        push ebp
        call {rva(GET_DEVICE_FOR_SLOT)}
    slot_done:
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 4
    """

    get_round_coin = f"""
        push ebx
        push esi
        push edi
        push ecx
        mov esi, dword ptr [esp + 20]
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_round
        mov edi, eax
        push esi
        call {rva(LUA_GET_TOP)}
        add esp, 4
        cmp eax, 2
        jl stock_round
        push 2
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, edi
        jne stock_round
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        test eax, eax
        jnz no_round
        mov eax, dword ptr [ebx + {costume}]
        jmp return_round
    no_round:
        xor eax, eax
    return_round:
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
    stock_round:
        pop ecx
        pop edi
        pop esi
        pop ebx
        jmp {rva(GET_ROUND_COIN)}
    """

    set_round_coin = f"""
        push ebx
        push esi
        push edi
        push ecx
        mov esi, dword ptr [esp + 20]
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_set
        mov edi, eax
        push 1
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, edi
        jne stock_set

        push 2
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        test eax, eax
        jz remove_existing
        cmp eax, 1
        jne setter_done
        push 3
        push esi
        call {rva(LUA_CHECK_PLAYER)}
        add esp, 8
        cmp eax, {FIRST_COSTUME}
        jb setter_done
        cmp eax, {LAST_COSTUME}
        ja setter_done
        mov edi, eax
        cmp edi, dword ptr [ebx + {costume}]
        je setter_done
        call {peer_tag}
        test eax, eax
        jz setter_done
        call {code_rva + REMOVE_COSTUME}
        mov eax, edi
        call {code_rva + ADD_COSTUME}
        jmp setter_done
    remove_existing:
        call {code_rva + REMOVE_COSTUME}
    setter_done:
        xor eax, eax
        pop ecx
        pop edi
        pop esi
        pop ebx
        ret 4
    stock_set:
        pop ecx
        pop edi
        pop esi
        pop ebx
        jmp {rva(SET_ROUND_COINS)}
    """

    track_costume = f"""
        cmp dword ptr [ebx + {tag}], 0
        je track_done
        call {peer}
        cmp eax, 4
        jb track_done
        jmp {code_rva + REMOVE_COSTUME}
    track_done:
        ret
    """

    remove_costume = f"""
        push esi
        mov esi, dword ptr [ebx + {gateway}]
        test esi, esi
        jz clear_costume
        cmp esi, dword ptr [ebx + {tag_gateway}]
        jne clear_costume
        cmp dword ptr [ebx + {tag}], 0
        je clear_costume
        cmp dword ptr [ebx + {event_bus}], 0
        je clear_costume
        mov ecx, esi
        push 0
        push dword ptr [ebx + {costume}]
        call {rva(GATEWAY_FIND_TAG)}
        cmp dword ptr [ebx + {tag}], eax
        jne clear_costume
        cmp dword ptr [eax + 0x10], 9
        jne clear_costume
        cmp dword ptr [eax + 0x14], 1
        jne clear_costume
        mov ecx, esi
        push 0
        push dword ptr [ebx + {costume}]
        call {rva(GATEWAY_REMOVE_TAG)}
    clear_costume:
        mov dword ptr [ebx + {costume}], 0
        mov dword ptr [ebx + {tag}], 0
        mov dword ptr [ebx + {tag_gateway}], 0
        pop esi
        ret
    """

    add_costume = f"""
        push esi
        push edi
        mov edi, eax
        mov esi, dword ptr [ebx + {gateway}]
        test esi, esi
        jz add_done
        cmp dword ptr [ebx + {event_bus}], 0
        je add_done
        xor edx, edx
    find_empty_tag:
        imul ecx, edx, 0x230
        cmp dword ptr [esi + ecx + 0x78], 0xff
        je empty_tag_found
        inc edx
        cmp edx, 12
        jb find_empty_tag
        jmp add_done
    empty_tag_found:
        mov ecx, esi
        push 0
        push edi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jnz add_done
        push 0
        push 0
        push 0
        push 0
        push 0
        push 1
        push edi
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_ADD_TAG)}
        mov ecx, esi
        push 0
        push edi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz add_done
        cmp dword ptr [eax + 0x10], 9
        jne add_done
        cmp dword ptr [eax + 0x14], 1
        jne add_done
        mov dword ptr [ebx + {costume}], edi
        mov dword ptr [ebx + {tag}], eax
        mov dword ptr [ebx + {tag_gateway}], esi
    add_done:
        pop edi
        pop esi
        ret
    """

    return (
        (FIND_JOIN_PAD, find_joining_pad), (REPAIR_SLOT, repair_binding),
        (GET_SLOT, device_for_slot), (GET_COSTUME, get_round_coin),
        (SET_COSTUME, set_round_coin), (TRACK_COSTUME, track_costume),
        (REMOVE_COSTUME, remove_costume), (ADD_COSTUME, add_costume),
    )
