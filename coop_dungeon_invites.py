"""Show portal invitations on the receiving local player's viewport."""

from build_toybox_test import EVENT_BUS, GAME_PLAYERS, GET_IMAGE_BASE, PRIMARY_PLAYER, ZONE_MANAGER, rva
from coop_arenas_discs import WORLD_PROPERTY_INTEGER
from coop_camera import ACTIVE_VIEWPORT_COUNT, BRAVE_PLAYSET_ID, KYLN_PLAYSET_ID, PLAYER_VIEWPORT, PLAYSET_UNIQUE_ID
from coop_collection_native import PEER
from coop_menu_input import ACTIVITY_MANAGER, COMPARE_STRINGS, FIND_ACTIVITY_BY_ID, MATCH_TRAVEL_ACTIVITY


CAPTURE_DUNGEON_INVITE = 0x6000
FIND_PENDING_DUNGEON_INVITE = 0x6120
VIEW_DUNGEON_INVITE = 0x6280
ROUTE_DUNGEON_NOTICE = 0x6700
TICK_PRIMARY_INVITE_NOTICE = 0x6AD0
PRIMARY_INVITE_NOTICE = 0x6BF0
LOCAL_INVITE_NAME = 0x6CB0

PRIMARY_NOTICE_ID = 4
PRIMARY_NOTICE_HANDLE = 8
DUNGEON_INVITE_STATE_SIZE = 12
SHOW_HOST_LOBBY = 0xB64E30
SHOW_CHALLENGE_INFO = 0xB4AE30
VIEW_INVITES = 0xB53450
GET_ENTITY = 0x783CE0
UPDATE_INVITE_PERCEPTION = 0xB37EC0
DISPATCH_PERCEPTION = 0x6CDF20
PERCEPTION_ENTER = 0x166880C
PERCEPTION_EXIT = 0x166881C
ACTIVITY_INVITE = 0x166882C
POST_HUD_NOTICE = 0xB5D3B0
ACTIVITY_INVITE_SCREEN_EVENT = 0x1668F50
SCREEN_MANAGER = 0x1AB4354
CREATE_SCREEN = 0x1217CA0
SET_SCREEN_TEXT = 0x1216120
SET_SCREEN_FLAG = 0x1216140
SHOW_SCREEN = 0x1217DC0
RESOLVE_SCREEN = 0xB38030
MISSION_COMPLETE_SCREEN = 0x166B570
MISSION_NAME = 0x166B554
SHOW_VIEW_INVITES = 0x166B538
AUTO_CLOSE = 0x166B548
DUNGEON_INVITE_CALLS = (
    (0xD6F6A4, SHOW_HOST_LOBBY, CAPTURE_DUNGEON_INVITE),
    (0xB3C69D, UPDATE_INVITE_PERCEPTION, ROUTE_DUNGEON_NOTICE),
    (0xC44B86, POST_HUD_NOTICE, PRIMARY_INVITE_NOTICE),
)
DUNGEON_INVITE_POINTERS = ((0x166684C, VIEW_INVITES, VIEW_DUNGEON_INVITE),)


def dungeon_invite_hooks(code_rva, state_rva):
    base = code_rva + GET_IMAGE_BASE
    pending = state_rva
    players = rva(GAME_PLAYERS)

    # This door-transition call receives the exact activity ID after the
    # game attaches the door callback and registers the invitation.
    capture = f"""
        push ebx
        push esi
        mov esi, dword ptr [esp + 32]
        push dword ptr [esp + 32]
        push dword ptr [esp + 32]
        push dword ptr [esp + 32]
        push dword ptr [esp + 32]
        push dword ptr [esp + 32]
        push dword ptr [esp + 32]
        call {rva(SHOW_HOST_LOBBY)}
        push eax
        test esi, esi
        js capture_done
        call {base}
        call {code_rva + PEER}
        cmp eax, 4
        jae capture_done
        mov ecx, dword ptr [ebx + {players}]
        cmp dword ptr [ecx + 0x98], 2
        jne capture_done
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        test ecx, ecx
        jz capture_done
        mov eax, dword ptr [ecx + 0x168]
        test eax, eax
        jz capture_done
        push 0
        push 0
        push eax
        lea edx, [ebx + {rva(PLAYSET_UNIQUE_ID)}]
        push edx
        call {rva(WORLD_PROPERTY_INTEGER)}
        cmp eax, {KYLN_PLAYSET_ID}
        je record_invite
        cmp eax, {BRAVE_PLAYSET_ID}
        jne capture_done
    record_invite:
        inc esi
        mov dword ptr [ebx + {pending}], esi
    capture_done:
        pop eax
        pop esi
        pop ebx
        ret 24
    """

    # Return ID + 1 in EAX, the recipient slot in EDX and its avatar in ECX.
    # Resolve the current activity every time. Records can be freed on cancel
    # or as a world unloads.
    find = f"""
        push esi
        push edi
        push ebp
        mov esi, dword ptr [ebx + {pending}]
        test esi, esi
        jz no_invite
        call {code_rva + PEER}
        cmp eax, 4
        jae clear_invite
        mov edi, eax
        mov ecx, dword ptr [ebx + {players}]
        cmp dword ptr [ecx + 0x98], 2
        jne clear_invite
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae clear_invite
        mov ebp, eax
        mov ecx, dword ptr [ebx + {rva(ACTIVITY_MANAGER)}]
        test ecx, ecx
        jz clear_invite
        lea eax, [esi - 1]
        push eax
        call {rva(FIND_ACTIVITY_BY_ID)}
        test eax, eax
        jz clear_invite
        call {code_rva + MATCH_TRAVEL_ACTIVITY}
        jne clear_invite
        mov ecx, dword ptr [ebx + {players}]
        mov ecx, dword ptr [ecx + 0xe8]
        imul edx, ebp, 0x48
        mov edx, dword ptr [ecx + edx + 0x40]
        cmp dword ptr [eax], edx
        je match_recipient
        imul edx, edi, 0x48
        mov edx, dword ptr [ecx + edx + 0x40]
        cmp dword ptr [eax], edx
        jne clear_invite
        xchg edi, ebp
    match_recipient:
        test byte ptr [eax + ebp*4 + 0x30], 8
        jnz clear_invite
        test byte ptr [eax + edi*4 + 0x30], 12
        jnz clear_invite
        imul edx, edi, 0x48
        mov ecx, dword ptr [ecx + edx + 0x40]
        test ecx, ecx
        jz clear_invite
        cmp dword ptr [eax + edi*4 + 0x10], ecx
        jne clear_invite
        mov eax, esi
        mov edx, edi
        jmp invite_found
    clear_invite:
        mov dword ptr [ebx + {pending}], 0
    no_invite:
        xor eax, eax
    invite_found:
        pop ebp
        pop edi
        pop esi
        ret
    """

    # The HUD's View Invites action supplies the actor that pressed the
    # button. Open the portal confirmation only for the pending recipient.
    view = f"""
        push ebx
        push esi
        push ecx
        call {base}
        call {code_rva + FIND_PENDING_DUNGEON_INVITE}
        test eax, eax
        jz stock_view
        mov esi, edx
        push ecx
        push dword ptr [esp + 24]
        call {rva(GET_ENTITY)}
        add esp, 4
        pop edx
        test eax, eax
        jz stock_view
        cmp dword ptr [eax + 4], edx
        jne stock_view
        push edx
        push esi
        call {rva(SHOW_CHALLENGE_INFO)}
        add esp, 8
        pop ecx
        pop esi
        pop ebx
        ret 12
    stock_view:
        pop ecx
        pop esi
        pop ebx
        jmp {rva(VIEW_INVITES)}
    """

    return (
        (CAPTURE_DUNGEON_INVITE, capture),
        (FIND_PENDING_DUNGEON_INVITE, find),
        (VIEW_DUNGEON_INVITE, view),
    )


def dungeon_invite_notice_hook(code_rva):
    # Stock binds View Invites to a nearby interactable if there is one.
    # Bind this portal invitation to its recipient's avatar so the prompt
    # and the button still work near companions and other interactables.
    return ROUTE_DUNGEON_NOTICE, f"""
        push ebx
        push esi
        push edi
        push ecx
        call {code_rva + GET_IMAGE_BASE}
        mov esi, dword ptr [esp + 20]
        cmp dword ptr [esi + 4], 0
        je stock_notice
        call {code_rva + FIND_PENDING_DUNGEON_INVITE}
        test eax, eax
        jz stock_notice
        cmp edx, dword ptr [esp + 24]
        jne stock_notice
        mov edi, ecx
        mov eax, dword ptr [esi]
        cmp eax, edi
        je notice_done
        mov ecx, dword ptr [ebx + {rva(EVENT_BUS)}]
        test ecx, ecx
        jz stock_notice
        test eax, eax
        jz show_notice
        push eax
        push eax
        lea edx, [ebx + {rva(ACTIVITY_INVITE)}]
        push edx
        lea edx, [ebx + {rva(PERCEPTION_EXIT)}]
        push edx
        call {rva(DISPATCH_PERCEPTION)}
    show_notice:
        mov dword ptr [esi], edi
        mov ecx, dword ptr [ebx + {rva(EVENT_BUS)}]
        push edi
        push edi
        lea edx, [ebx + {rva(ACTIVITY_INVITE)}]
        push edx
        lea edx, [ebx + {rva(PERCEPTION_ENTER)}]
        push edx
        call {rva(DISPATCH_PERCEPTION)}
    notice_done:
        pop ecx
        pop edi
        pop esi
        pop ebx
        ret 8
    stock_notice:
        pop ecx
        pop edi
        pop esi
        pop ebx
        jmp {rva(UPDATE_INVITE_PERCEPTION)}
    """


def primary_invite_notice_hooks(code_rva, state_rva):
    base = code_rva + GET_IMAGE_BASE
    screen_manager = rva(SCREEN_MANAGER)
    notice_id = state_rva + PRIMARY_NOTICE_ID
    notice_handle = state_rva + PRIMARY_NOTICE_HANDLE

    # Create the stock invitation banner on the primary player's actual
    # viewport after the split. Its normal perception callback can be lost
    # when the portal is opened by the guest while the view is shared.
    tick = f"""
        push esi
        push edi
        call {code_rva + FIND_PENDING_DUNGEON_INVITE}
        mov esi, eax
        mov edi, edx
        test esi, esi
        jz clear_notice
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, edi
        je check_notice
    clear_notice:
        xor esi, esi
    check_notice:
        cmp esi, dword ptr [ebx + {notice_id}]
        je tick_done
        mov ecx, dword ptr [ebx + {screen_manager}]
        test ecx, ecx
        jz forget_notice
        mov eax, dword ptr [ebx + {notice_handle}]
        test eax, eax
        jz forget_notice
        push eax
        call {rva(RESOLVE_SCREEN)}
        test eax, eax
        jz forget_notice
        mov ecx, eax
        mov edx, dword ptr [eax]
        push 0
        call dword ptr [edx + 0x10]
    forget_notice:
        mov dword ptr [ebx + {notice_handle}], 0
        mov dword ptr [ebx + {notice_id}], 0
        test esi, esi
        jz tick_done
        cmp dword ptr [ebx + {rva(ACTIVE_VIEWPORT_COUNT)}], 2
        jne tick_done
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        push 0
        push edi
        call {rva(PLAYER_VIEWPORT)}
        cmp eax, 2
        jae tick_done
        mov ecx, dword ptr [ebx + {screen_manager}]
        test ecx, ecx
        jz tick_done
        push edi
        push eax
        push 0
        lea edx, [ebx + {rva(MISSION_COMPLETE_SCREEN)}]
        push edx
        call {rva(CREATE_SCREEN)}
        test eax, eax
        jz tick_done
        mov edi, eax
        lea eax, [ebx + {code_rva + LOCAL_INVITE_NAME}]
        push eax
        lea eax, [ebx + {rva(MISSION_NAME)}]
        push eax
        mov ecx, edi
        call {rva(SET_SCREEN_TEXT)}
        push 0
        lea eax, [ebx + {rva(AUTO_CLOSE)}]
        push eax
        mov ecx, edi
        call {rva(SET_SCREEN_FLAG)}
        push 1
        lea eax, [ebx + {rva(SHOW_VIEW_INVITES)}]
        push eax
        mov ecx, edi
        call {rva(SET_SCREEN_FLAG)}
        mov ecx, dword ptr [ebx + {screen_manager}]
        push edi
        call {rva(SHOW_SCREEN)}
        mov eax, dword ptr [edi + 0x2c]
        test eax, eax
        jz tick_done
        mov dword ptr [ebx + {notice_handle}], eax
        mov dword ptr [ebx + {notice_id}], esi
    tick_done:
        pop edi
        pop esi
        ret
    """

    # Keep ordinary notices and the guest's working notice on the stock path.
    # Only skip a duplicate perception callback for the primary recipient.
    stock_notice = f"""
        push ebx
        push esi
        push ecx
        call {base}
        call {code_rva + FIND_PENDING_DUNGEON_INVITE}
        test eax, eax
        jz dispatch_stock_notice
        cmp edx, dword ptr [esp + 24]
        jne dispatch_stock_notice
        mov esi, edx
        mov ecx, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, esi
        jne dispatch_stock_notice
        lea eax, [ebx + {rva(ACTIVITY_INVITE_SCREEN_EVENT)}]
        push eax
        push dword ptr [esp + 20]
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        jne dispatch_stock_notice
        pop ecx
        pop esi
        pop ebx
        ret 16
    dispatch_stock_notice:
        pop ecx
        pop esi
        pop ebx
        jmp {rva(POST_HUD_NOTICE)}
    """

    title = ".byte " + ", ".join(str(byte) for byte in b"@LevelChangeRequest\0")
    return (
        (TICK_PRIMARY_INVITE_NOTICE, tick),
        (PRIMARY_INVITE_NOTICE, stock_notice),
        (LOCAL_INVITE_NAME, title),
    )
