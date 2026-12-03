
"""Extend the verified 2.0 game modes and virtual base for the local guest."""

from build_toybox_test import (
    BLACK_WIDOW, EVENT_BUS, GAME_PLAYERS, GATEWAY, GATEWAY_ADD_TAG, GATEWAY_FIND_TAG,
    GATEWAY_REMOVE_TAG, GET_IMAGE_BASE, IRON_MAN, IS_TOY_BOX_WORLD, PRIMARY_PLAYER,
    WORLD_IS_INTRO, WORLD_PROPERTY_BOOL,
    ZONE_MANAGER, rva,
)
from coop_collection_native import LUA_CHECK_PLAYER, LUA_GET_TOP, PEER, PLAYER_OF_AVATAR
from coop_player_slot import GET_ROUND_COIN, LUA_PUSH_INTEGER, SET_ROUND_COINS, STATE_SIZE

JOINING_COOP_WORLD = STATE_SIZE
GUEST_ROUND = STATE_SIZE + 4
GUEST_HEX = GUEST_ROUND + 12
ACTIVE_ROUND = GUEST_HEX + 12
ROUND_GATEWAY = ACTIVE_ROUND + 12
ARENA_DISC_STATE_SIZE = ROUND_GATEWAY + 4

CHECK_COOP_WORLD = 0x2800
JOIN_WORLD_TYPE = 0x2900
SELECT_FIGURE = 0x2980
GET_GUEST_ROUND = 0x2B00
SET_GUEST_ROUND = 0x2C00
GET_GUEST_HEX = 0x2D00
SET_GUEST_HEX = 0x2E00
READER_UPDATE = 0x2F00
UPDATE_ROUND = 0x3080
HEX_ADD_TAG = 0x3300
HEX_REMOVE_TAG = 0x3400
HEX_APPLY = 0x3480
HEX_REMOVE = 0x34E0
HEX_TARGET = 0x3540
HEX_IS_WORLD_EFFECT = 0x3650
PLAYER_BUTTON_ICONS = 0x3880
LOCAL_COMBAT_PAIR = 0x3900
ARENA_TEAM_RELATION = 0x3A40
ARENA_FRIENDLY_TARGET = 0x3B80
ARENA_FRIENDLY_FIRE = 0x3C00

IS_PLAYSET = 0x15E0AF8
IS_CRAWL = 0x165CDC4
IS_DEFENSE = 0x165CDB4
IS_SKIRMISH = 0x167F210
IS_TRANSITION = 0x15DE498
PLAYSET_PROPERTIES = 0x16FF6C4
WORLD_PROPERTY_STRING = 0x10B4C30
WORLD_PROPERTY_INTEGER = 0x10B4B10
WORLD_FIGURE_FAMILY = 0x15BDE84
STRING_COMPARE = 0x42C06F
EMPTY_STRING = 0x159C934
STITCH = 1000118
MERIDA = 1000119

SET_HEX_COINS = 0xB5FB90
GET_HEX_COIN = 0xB2F0C0
UPDATE_READER_TAGS = 0xB37050
APPLY_DISC_EFFECT = 0xDA8A90
REMOVE_DISC_EFFECT = 0xDBB640
TRANSLATE_LABEL = 0x8225A0
TRANSLATE_WITH_SELECTED_ICONS = 0x8225E4
LOCALIZATION_DEBUG_FLAG = 0x1A444F6
GUEST_DISC_UID_HIGH = 0x44493202
SAME_TEAM = 0x1427E50
FRIENDLY_TARGET = 0x1436570
FRIENDLY_FIRE = 0x1436600
FRIENDLY_FIRE_COMPONENT_ID = 0x1AB71AC
FIND_ACTOR_COMPONENT = 0x6DE640

# These assets change the scene itself and affect both viewports. The IDs
# come from the Skydome and TextureSet entries in 2.0's virtualreaderdata.lua.
WORLD_HEX_DISCS = (
    4000044, 4000045, 4000046, 4000048, 4000049, 4000051, 4000052,
    4000053, 4000054, 4000055, 4000057, 4000058, 4000060, 4000061,
    4000065, 4000066, 4000067, 4000068, 4000069, 4000070,
    4000101, 4000102, 4000103, 4000104, 4000105, 4000106,
    4000108, 4000109, 4000110, 4000111, 4000112, 4000113,
    4000116, 4000117, 4000118, 4000119, 4000120, 4000121, 4000122,
    4000124, 4000125, 4000126, 4000127, 4000128, 4000132, 4000167,
)

DISC_POINTERS = (
    (0xB6D314, SET_ROUND_COINS, SET_GUEST_ROUND),
    (0xB6D35A, GET_ROUND_COIN, GET_GUEST_ROUND),
    (0xB6D28B, SET_HEX_COINS, SET_GUEST_HEX),
    (0xB6D2D1, GET_HEX_COIN, GET_GUEST_HEX),
    (0x169E10C, APPLY_DISC_EFFECT, HEX_APPLY),
    (0x169E104, REMOVE_DISC_EFFECT, HEX_REMOVE),
)
ARENA_DISC_CALLS = (
    (0x10B8FF8, IS_TOY_BOX_WORLD, JOIN_WORLD_TYPE),
    (0xB6388E, UPDATE_READER_TAGS, READER_UPDATE),
    (0xB370FC, GATEWAY_ADD_TAG, HEX_ADD_TAG),
    (0xB370CD, GATEWAY_REMOVE_TAG, HEX_REMOVE_TAG),
    (0x827DC9, TRANSLATE_LABEL, PLAYER_BUTTON_ICONS),
    (0x829388, TRANSLATE_LABEL, PLAYER_BUTTON_ICONS),
    (0x82953C, TRANSLATE_LABEL, PLAYER_BUTTON_ICONS),
    (0x1436594, SAME_TEAM, ARENA_TEAM_RELATION),
    (0x1436634, SAME_TEAM, ARENA_TEAM_RELATION),
    (0xC5FC1E, FRIENDLY_TARGET, ARENA_FRIENDLY_TARGET),
    (0xC8982E, FRIENDLY_TARGET, ARENA_FRIENDLY_TARGET),
    (0xC98075, FRIENDLY_FIRE, ARENA_FRIENDLY_FIRE),
    (0x14366F1, FRIENDLY_FIRE, ARENA_FRIENDLY_FIRE),
    (0x1436739, FRIENDLY_FIRE, ARENA_FRIENDLY_FIRE),
)


def choose_world_figure(code_rva):
    return f"""
        call {code_rva + SELECT_FIGURE}
        mov edi, eax
        test edi, edi
        jz figure_unavailable
    """


def arenas_and_discs_hooks(code_rva, state_rva):
    get_base = code_rva + GET_IMAGE_BASE
    peer = code_rva + PEER
    join_scope = state_rva + JOINING_COOP_WORLD
    guest_round = state_rva + GUEST_ROUND
    guest_hex = state_rva + GUEST_HEX
    active_round = state_rva + ACTIVE_ROUND
    round_gateway = state_rva + ROUND_GATEWAY
    marker = GUEST_DISC_UID_HIGH

    def world_flag(flag):
        return f"""
            mov ecx, edi
            push 0
            push 0
            push ebp
            lea eax, [ebx + {rva(flag)}]
            push eax
            call {rva(WORLD_PROPERTY_BOOL)}
            test al, al
        """

    check_world = f"""
        push edi
        push ebp
        mov edi, ecx
        mov ebp, eax
        {world_flag(IS_TRANSITION)}
        jnz world_blocked
        {world_flag(IS_PLAYSET)}
        jnz world_allowed
        {world_flag(WORLD_IS_INTRO)}
        jnz world_blocked
        mov ecx, edi
        push ebp
        call {rva(IS_TOY_BOX_WORLD)}
        test al, al
        jnz world_allowed
        {world_flag(IS_CRAWL)}
        jnz world_allowed
        {world_flag(IS_DEFENSE)}
        jnz world_allowed
        {world_flag(IS_SKIRMISH)}
        jnz world_allowed
    world_blocked:
        xor eax, eax
        jmp world_done
    world_allowed:
        mov eax, 1
    world_done:
        pop ebp
        pop edi
        ret
    """

    # The drop-in routine distinguishes Toy Box from adventure profile gates.
    # Use the broader world check only inside our locally initiated join.
    join_world_type = f"""
        push ebx
        call {get_base}
        cmp dword ptr [ebx + {join_scope}], 0
        je stock_world
        mov eax, dword ptr [esp + 8]
        call {code_rva + CHECK_COOP_WORLD}
        pop ebx
        ret 4
    stock_world:
        pop ebx
        jmp {rva(IS_TOY_BOX_WORLD)}
    """

    def select_pair(label, first, second):
        return f"""
        {label}:
            mov edi, {first}
            mov ebp, {second}
            jmp find_free_sku
        """

    select_figure = f"""
        push edi
        push ebp
        mov edi, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        mov ebp, dword ptr [edi + 0x168]
        {world_flag(IS_PLAYSET)}
        jz non_playset
        lea eax, [ebx + {rva(EMPTY_STRING)}]
        push eax
        push 0
        push ebp
        lea eax, [ebx + {rva(PLAYSET_PROPERTIES)}]
        push eax
        mov ecx, edi
        call {rva(WORLD_PROPERTY_STRING)}
        test eax, eax
        jz no_free_sku
        mov ebp, eax
        lea eax, [ebx + {rva(0x1667208)}]
        push eax
        push ebp
        call {rva(STRING_COMPARE)}
        add esp, 8
        test eax, eax
        jz guardians_pair
        lea eax, [ebx + {rva(0x16671FC)}]
        push eax
        push ebp
        call {rva(STRING_COMPARE)}
        add esp, 8
        test eax, eax
        jz spider_pair
        lea eax, [ebx + {rva(0x1667214)}]
        push eax
        push ebp
        call {rva(STRING_COMPARE)}
        add esp, 8
        test eax, eax
        jne no_free_sku

        {select_pair("avengers_pair", 1000103, 1000110)}
        {select_pair("guardians_pair", 1000112, 1000105)}
        {select_pair("spider_pair", 1000115, 1000108)}
    non_playset:
        mov ecx, edi
        push 0
        push 0
        push ebp
        lea eax, [ebx + {rva(WORLD_FIGURE_FAMILY)}]
        push eax
        call {rva(WORLD_PROPERTY_INTEGER)}
        cmp eax, 3
        je disney_pair
        {select_pair("toybox_pair", IRON_MAN, BLACK_WIDOW)}
        {select_pair("disney_pair", STITCH, MERIDA)}
    find_free_sku:
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz sku_found
        mov edi, ebp
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz sku_found
    no_free_sku:
        xor edi, edi
    sku_found:
        mov eax, edi
        pop ebp
        pop edi
        ret
    """

    def get_coin(original, desired, valid_slots):
        return f"""
            push ebx
            push esi
            push edi
            push ecx
            mov esi, dword ptr [esp + 20]
            call {get_base}
            push esi
            call {rva(LUA_GET_TOP)}
            add esp, 4
            cmp eax, 2
            jb stock_get
            push 2
            push esi
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            mov edi, eax
            call {peer}
            cmp eax, 4
            jae stock_get
            cmp eax, edi
            jne stock_get
            push 1
            push esi
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            cmp eax, {valid_slots}
            jae no_coin
            mov eax, dword ptr [ebx + eax*4 + {desired}]
            push eax
            push esi
            call {rva(LUA_PUSH_INTEGER)}
            add esp, 8
            mov eax, 1
            jmp get_done
        no_coin:
            xor eax, eax
        get_done:
            pop ecx
            pop edi
            pop esi
            pop ebx
            ret 4
        stock_get:
            pop ecx
            pop edi
            pop esi
            pop ebx
            jmp {rva(original)}
        """

    def set_coins(original, desired, first_id, last_id):
        return f"""
            push ebx
            push esi
            push edi
            push ebp
            push ecx
            mov esi, dword ptr [esp + 24]
            call {get_base}
            push 1
            push esi
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            mov edi, eax
            call {peer}
            cmp eax, 4
            jae stock_set
            cmp eax, edi
            jne stock_set
            push 2
            push esi
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            mov ebp, eax
            xor edi, edi
        next_coin:
            xor eax, eax
            cmp edi, ebp
            jge store_coin
            lea eax, [edi + 3]
            push eax
            push esi
            call {rva(LUA_CHECK_PLAYER)}
            add esp, 8
            cmp eax, {first_id}
            jb invalid_coin
            cmp eax, {last_id}
            jbe store_coin
        invalid_coin:
            xor eax, eax
        store_coin:
            mov dword ptr [ebx + edi*4 + {desired}], eax
            inc edi
            cmp edi, 3
            jb next_coin
            xor eax, eax
            pop ecx
            pop ebp
            pop edi
            pop esi
            pop ebx
            ret 4
        stock_set:
            pop ecx
            pop ebp
            pop edi
            pop esi
            pop ebx
            jmp {rva(original)}
        """

    # The virtual reader's stock hex tray has three positions shared by the
    # base. Keep each menu's selections separate and give stock a merged
    # snapshot only while it reconciles the physical tray.
    update_reader = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov esi, ecx
        call {get_base}
        call {peer}
        cmp eax, 4
        jb try_merge
        xor eax, eax
        mov dword ptr [ebx + {guest_hex}], eax
        mov dword ptr [ebx + {guest_hex + 4}], eax
        mov dword ptr [ebx + {guest_hex + 8}], eax
        mov dword ptr [ebx + {guest_round}], eax
        mov dword ptr [ebx + {guest_round + 4}], eax
        mov dword ptr [ebx + {guest_round + 8}], eax
        jmp tick_stock
    try_merge:
        push dword ptr [esi + 0x44]
        push dword ptr [esi + 0x40]
        push dword ptr [esi + 0x3c]
        xor edi, edi
        xor ebp, ebp
    host_coins:
        mov eax, dword ptr [esp + edi*4]
        test eax, eax
        jz next_host_coin
        mov dword ptr [esi + ebp*4 + 0x3c], eax
        inc ebp
    next_host_coin:
        inc edi
        cmp edi, 3
        jb host_coins
        xor edi, edi
    guest_coins:
        cmp ebp, 3
        jae update_merged
        mov eax, dword ptr [ebx + edi*4 + {guest_hex}]
        test eax, eax
        jz next_guest_coin
        cmp eax, dword ptr [esp]
        je next_guest_coin
        cmp eax, dword ptr [esp + 4]
        je next_guest_coin
        cmp eax, dword ptr [esp + 8]
        je next_guest_coin
        mov dword ptr [esi + ebp*4 + 0x3c], eax
        inc ebp
    next_guest_coin:
        inc edi
        cmp edi, 3
        jb guest_coins
    empty_tail:
        cmp ebp, 3
        jae update_merged
        mov dword ptr [esi + ebp*4 + 0x3c], 0
        inc ebp
        jmp empty_tail
    update_merged:
        mov ecx, esi
        call {rva(UPDATE_READER_TAGS)}
        pop dword ptr [esi + 0x3c]
        pop dword ptr [esi + 0x40]
        pop dword ptr [esi + 0x44]
        jmp tick_round
    tick_stock:
        mov ecx, esi
        call {rva(UPDATE_READER_TAGS)}
    tick_round:
        cmp dword ptr [esi + 0x68], 0
        jg reader_done
        call {code_rva + UPDATE_ROUND}
        test eax, eax
        jz reader_done
        mov dword ptr [esi + 0x68], 5
    reader_done:
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret
    """

    update_round = f"""
        push esi
        xor edi, edi
        mov esi, dword ptr [ebx + {rva(GATEWAY)}]
        cmp esi, dword ptr [ebx + {round_gateway}]
        je gateway_same
        mov dword ptr [ebx + {round_gateway}], esi
        mov dword ptr [ebx + {active_round}], edi
        mov dword ptr [ebx + {active_round + 4}], edi
        mov dword ptr [ebx + {active_round + 8}], edi
    gateway_same:
        test esi, esi
        jz round_idle
        cmp dword ptr [ebx + {rva(EVENT_BUS)}], 0
        je round_idle
    live_coins:
        mov ebp, dword ptr [ebx + edi*4 + {active_round}]
        test ebp, ebp
        jz next_live_coin
        push {marker}
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz clear_missing
        cmp ebp, dword ptr [ebx + {guest_round}]
        je next_live_coin
        cmp ebp, dword ptr [ebx + {guest_round + 4}]
        je next_live_coin
        cmp ebp, dword ptr [ebx + {guest_round + 8}]
        je next_live_coin
        push {marker}
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_REMOVE_TAG)}
        mov dword ptr [ebx + edi*4 + {active_round}], 0
        jmp round_changed
    clear_missing:
        mov dword ptr [ebx + edi*4 + {active_round}], 0
    next_live_coin:
        inc edi
        cmp edi, 3
        jb live_coins
        xor edi, edi
    choose_round:
        mov ebp, dword ptr [ebx + edi*4 + {guest_round}]
        test ebp, ebp
        jz next_round
        cmp ebp, dword ptr [ebx + {active_round}]
        je next_round
        cmp ebp, dword ptr [ebx + {active_round + 4}]
        je next_round
        cmp ebp, dword ptr [ebx + {active_round + 8}]
        jne find_round_slot
    next_round:
        inc edi
        cmp edi, 3
        jb choose_round
        jmp round_idle
    find_round_slot:
        xor edi, edi
    check_round_slot:
        cmp dword ptr [ebx + edi*4 + {active_round}], 0
        je round_slot_found
        inc edi
        cmp edi, 3
        jb check_round_slot
        jmp round_idle
    round_slot_found:
        xor edx, edx
    check_tag_room:
        imul ecx, edx, 0x230
        cmp dword ptr [esi + ecx + 0x78], 0xff
        je add_round
        inc edx
        cmp edx, 12
        jb check_tag_room
        jmp round_idle
    add_round:
        push 0
        push 0
        push 0
        push 0
        push 0
        push 1
        push ebp
        push {marker}
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_ADD_TAG)}
        push {marker}
        push ebp
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz round_idle
        mov dword ptr [ebx + edi*4 + {active_round}], ebp
    round_changed:
        mov eax, 1
        pop esi
        ret
    round_idle:
        xor eax, eax
        pop esi
        ret
    """

    # The UID encodes the owner of each virtual disc while it is on the
    # base, including during removal after the menu's choices have changed.
    hex_add = f"""
        push ebx
        call {get_base}
        mov eax, dword ptr [esp + 0x10]
        cmp eax, dword ptr [ebx + {guest_hex}]
        je tag_guest
        cmp eax, dword ptr [ebx + {guest_hex + 4}]
        je tag_guest
        cmp eax, dword ptr [ebx + {guest_hex + 8}]
        jne add_hex_stock
    tag_guest:
        mov dword ptr [esp + 0xc], {marker}
    add_hex_stock:
        pop ebx
        jmp {rva(GATEWAY_ADD_TAG)}
    """
    hex_remove = f"""
        push ecx
        push dword ptr [esp + 12]
        push dword ptr [esp + 12]
        call {rva(GATEWAY_FIND_TAG)}
        pop ecx
        test eax, eax
        jnz stock_remove
        mov dword ptr [esp + 8], {marker}
    stock_remove:
        jmp {rva(GATEWAY_REMOVE_TAG)}
    """

    def route_hex(original, stack_bytes):
        return f"""
            push ebx
            push ecx
            call {get_base}
            lea edx, [esp + 12]
            call {code_rva + HEX_TARGET}
            pop ecx
            pop ebx
            test eax, eax
            jz ignore_effect
            jmp {rva(original)}
        ignore_effect:
            ret {stack_bytes}
        """

    hex_target = f"""
        cmp dword ptr [edx], 2
        jne effect_allowed
        mov eax, dword ptr [edx + 8]
        cmp eax, 4000000
        jb effect_allowed
        cmp eax, 4999999
        ja effect_allowed
        cmp eax, dword ptr [edx + 0xc]
        jne effect_allowed
        call {code_rva + HEX_IS_WORLD_EFFECT}
        test eax, eax
        jnz effect_allowed
        cmp dword ptr [edx + 0x10], {marker}
        je guest_effect
        cmp dword ptr [edx + 0x10], 0
        jne effect_allowed
        push edx
        call {peer}
        pop edx
        cmp eax, 4
        jae effect_allowed
        cmp eax, dword ptr [edx + 0x14]
        je effect_blocked
        jmp effect_allowed
    guest_effect:
        push edx
        call {peer}
        pop edx
        cmp eax, 4
        jae effect_blocked
        cmp eax, dword ptr [edx + 0x14]
        jne effect_blocked
    effect_allowed:
        mov eax, 1
        ret
    effect_blocked:
        xor eax, eax
        ret
    """

    hex_is_world = "\n".join(f"cmp eax, {sku}\nje is_world" for sku in WORLD_HEX_DISCS) + """
        xor eax, eax
        ret
    is_world:
        mov eax, 1
        ret
    """

    # Both Flash translation and Lua TranslateText pass the owning player
    # as argument five. Use the stock gamepad string table for the guest.
    player_icons = f"""
        push ebx
        call {get_base}
        call {peer}
        cmp eax, 4
        jae stock_icons
        cmp eax, dword ptr [esp + 0x18]
        jne stock_icons
        mov edx, ebx
        pop ebx
        push ecx
        push ebx
        mov bl, byte ptr [edx + {rva(LOCALIZATION_DEBUG_FLAG)}]
        mov byte ptr [edx + {rva(LOCALIZATION_DEBUG_FLAG)}], 0
        push esi
        mov dword ptr [esp + 8], 1
        jmp {rva(TRANSLATE_WITH_SELECTED_ICONS)}
    stock_icons:
        pop ebx
        jmp {rva(TRANSLATE_LABEL)}
    """

    # Return the two live avatar handles only for combat queries involving
    # the local guest in a Toy Box Game or skirmish. ESI is the source's
    # FriendlyFire component and EDI is the target's actor handle.
    local_combat_pair = f"""
        push edi
        push ebp
        test edi, edi
        jz no_combat_pair
        cmp dword ptr [esi], edi
        je no_combat_pair
        call {peer}
        cmp eax, 4
        jae no_combat_pair
        imul eax, eax, 0x48
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        mov edx, dword ptr [ecx + 0xe8]
        mov ebp, dword ptr [edx + eax + 0x40]
        test ebp, ebp
        jz no_combat_pair
        cmp edi, ebp
        je guest_in_combat
        cmp dword ptr [esi], ebp
        jne no_combat_pair
    guest_in_combat:
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae no_combat_pair
        imul eax, eax, 0x48
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        mov edx, dword ptr [ecx + 0xe8]
        mov eax, dword ptr [edx + eax + 0x40]
        test eax, eax
        jz no_combat_pair
        push eax
        push ebp
        mov edi, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        xor eax, eax
        test edi, edi
        jz load_combat_pair
        mov ebp, dword ptr [edi + 0x168]
        test ebp, ebp
        jz load_combat_pair
        {world_flag(IS_TRANSITION)}
        jnz no_combat_mode
        {world_flag(IS_SKIRMISH)}
        jnz load_combat_pair
        {world_flag(IS_DEFENSE)}
        jnz load_combat_pair
        {world_flag(IS_CRAWL)}
        jmp load_combat_pair
    no_combat_mode:
        xor eax, eax
    load_combat_pair:
        pop edx
        test al, al
        pop eax
        jnz combat_pair_done
    no_combat_pair:
        xor eax, eax
    combat_pair_done:
        pop ebp
        pop edi
        ret
    """

    combat_query = f"""
        push ebx
        push esi
        push edi
        mov esi, ecx
        mov edi, dword ptr [esp + 0x10]
        call {get_base}
        call {code_rva + LOCAL_COMBAT_PAIR}
        test eax, eax
        jz stock_relation
    """

    stock_combat = """
        mov ecx, esi
        pop edi
        pop esi
        pop ebx
    """

    def allow_player_duel(original, argument_bytes):
        return combat_query + f"""
            cmp edi, eax
            je allow_hit
            cmp dword ptr [esi], eax
            jne stock_relation
        allow_hit:
            xor eax, eax
            {stock_combat}
            ret {argument_bytes}
        stock_relation:
            {stock_combat}
            jmp {rva(original)}
        """

    # Use the first avatar's faction relationship for guest/NPC comparisons
    # while keeping each actual avatar in the damage and targeting calls.
    arena_team_relation = combat_query + f"""
        cmp edi, edx
        jne guest_attacking
        mov edx, dword ptr [esi]
        cmp edx, eax
        je stock_relation
        test edx, edx
        jz stock_relation
        push eax
        push edx
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, -1
        pop eax
        jne stock_relation
        mov dword ptr [esp + 0x10], eax
        jmp stock_relation
    guest_attacking:
        cmp edi, eax
        je stock_relation
        push eax
        push edi
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, -1
        pop eax
        jne stock_relation
        movzx ecx, word ptr [ebx + {rva(FRIENDLY_FIRE_COMPONENT_ID)}]
        push ecx
        push eax
        call {rva(FIND_ACTOR_COMPONENT)}
        add esp, 8
        test eax, eax
        jz stock_relation
        mov esi, eax
    stock_relation:
        {stock_combat}
        jmp {rva(SAME_TEAM)}
    """

    return (
        (CHECK_COOP_WORLD, check_world), (JOIN_WORLD_TYPE, join_world_type),
        (SELECT_FIGURE, select_figure),
        (GET_GUEST_ROUND, get_coin(GET_ROUND_COIN, guest_round, 3)),
        (SET_GUEST_ROUND, set_coins(SET_ROUND_COINS, guest_round, 3000165, 3000193)),
        (GET_GUEST_HEX, get_coin(GET_HEX_COIN, guest_hex, 3)),
        (SET_GUEST_HEX, set_coins(SET_HEX_COINS, guest_hex, 4000000, 4999999)),
        (READER_UPDATE, update_reader), (UPDATE_ROUND, update_round),
        (HEX_ADD_TAG, hex_add), (HEX_REMOVE_TAG, hex_remove),
        (HEX_APPLY, route_hex(APPLY_DISC_EFFECT, 0x20)),
        (HEX_REMOVE, route_hex(REMOVE_DISC_EFFECT, 0x1c)),
        (HEX_TARGET, hex_target), (HEX_IS_WORLD_EFFECT, hex_is_world),
        (PLAYER_BUTTON_ICONS, player_icons), (LOCAL_COMBAT_PAIR, local_combat_pair),
        (ARENA_TEAM_RELATION, arena_team_relation),
        (ARENA_FRIENDLY_TARGET, allow_player_duel(FRIENDLY_TARGET, 4)),
        (ARENA_FRIENDLY_FIRE, allow_player_duel(FRIENDLY_FIRE, 8)),
    )
