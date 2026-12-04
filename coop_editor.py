"""Run the shared local map editor on the primary render viewport."""

from struct import pack, unpack

from build_toybox_test import (
    CHECK_WORLD, EVENT_BUS, FRONTEND_LAYER, GAME_PLAYERS, GET_IMAGE_BASE, INPUT_DRIVER, PRIMARY_PLAYER,
    WINDOWS_INPUT_VTABLE, XINPUT_DEVICE_VTABLE, ZONE_MANAGER, rva,
)
from coop_camera import (
    ACTIVE_VIEWPORT_COUNT, ADD_SHARED_SCREEN_REQUEST, CAMERA_TICK, PLAYER_VIEWPORT,
    REMOVE_SHARED_SCREEN_REQUEST, SHARED_SCREEN_OWNER, VIEWPORTS,
    STRING_INIT, STRING_RELEASE,
)
from coop_collection_native import PEER, PLAYER_OF_AVATAR
from coop_menu_input import COMPARE_STRINGS, FIND_PLAYER_SCREEN, GET_AVATAR_EDITOR, GET_OBJECT_EDITOR, READ_MENU_GAMEPAD
from coop_single_pad import CHOOSE_PAD, FIND_PRIMARY_INPUT, GAME_USES_WIN32_CONTROLS, HANDOFF_DRIVER, HANDOFF_JOINED


OPEN_SHARED_EDITOR = 0x6800
RELEASE_SHARED_EDITOR = 0x69A0
TICK_SHARED_EDITOR = 0x6A50
LOCK_EDITOR_PARTNER = 0x6CE0
UNLOCK_EDITOR_PARTNER = 0x6D60
EDITOR_FOCUSED_PLAYER = 0x6DD0
EDITOR_FOCUSED_VIEW = 0x6E30
EDITOR_LOCK_NAME = 0x6E90
CHECK_EDITOR_OPEN = 0x6EB0
KEEP_EDITOR_VIEW_COMPONENT = 0x6F00
EDITOR_INPUT_PLAYER = 0x6F30
BIND_EDITOR_CAMERA = 0x6F60
DETACH_EDITOR_COMPONENTS = 0x7630
EDITOR_MOUSE_DEVICE = 0x7000
EDITOR_CAMERA_AXIS = 0x70D0
EDITOR_CAMERA_GAMEPAD = 0x3200
EDITOR_CAMERA_CALIBRATION = 0x3EB0
EDITOR_CAMERA_CALIBRATION_VALUES = 0x3F50
EDITOR_MOUSE_POINTER = 0x71B0
EDITOR_BUTTON_DOWN = 0x7350
EDITOR_BUTTON_UP = 0x73B0
EDITOR_BUTTON_QUEUE = 0x7410
EDITOR_KEY_STICK_AXIS = 0x7470
EDITOR_RIBBON_INPUT = 0x1100
EDITOR_SCREEN_DEFINITION = 0x5F00
EDITOR_KEYBOARD_MOVIE = 0x5FC0
CLOSE_SHARED_EDITOR = 0x7740
RESTORE_EDITOR_VIEW = 0x7800
ATTACH_EDITOR_COMPONENTS = 0x7890
UPDATE_EDITOR_COMPONENTS = 0x78E0
QUEUE_GUEST_VISIBILITY = 0x7960
RESTORE_GUEST_VISIBILITY = 0x7A20
GET_RENDER_SCENE = 0x7BC0
RESTORE_NODE_VISIBILITY = 0x7C00
EDITOR_BLOCKS_JOIN = 0x7F30
GUARDED_EDITOR_OPEN = 0x7F80
JOIN_BLOCKS_EDITOR = 0x4B20
EDITOR_RIBBON_OPEN = 0x4BE0
GUARD_EDITOR_MODE = 0x4C40
QUEUE_JOIN_ON_EDITOR_OPEN = 0x4D00
EDITOR_BUTTON_ICONS = 0x4D80
EDITOR_BUTTON_LABELS = 0x4E30
REMEMBER_EDITOR_ICONS = 0x4FA0

EDITOR_PLAYERS = 0
EDITOR_AVATAR = 4
EDITOR_ZONE = 8
EDITOR_OWNS_REQUEST = 12
EDITOR_SLOT = 16
EDITOR_PARTNER = 20
EDITOR_CLOSING = 24
EDITOR_MOVES_VIEW = 28
GUEST_VISIBILITY_PLAYERS = 32
GUEST_VISIBILITY_ZONE = 36
GUEST_VISIBILITY_SLOT = 40
GUEST_VISIBILITY_TICKS = 44
EDITOR_OPEN_DEPTH = 48
EDITOR_ICON_MODE = 52
EDITOR_STATE_SIZE = 56

EDITOR_KEYBOARD_ICONS = 1
EDITOR_GAMEPAD_ICONS = 2

OPEN_EDITOR = 0xEF5400
SET_EDITOR_MODE = 0xEDDBC0
CLOSE_EDITOR = 0xEFC920
EDITOR_REQUEST_NAME = 0x16621BC  # RumpusEditorModeObject
FIND_OTHER_LOCAL_PLAYER = 0x109A590
ADD_PLAYER_CONTROL_LOCK = 0x10B9130
REMOVE_PLAYER_CONTROL_LOCK = 0x10B91A0
ACTIVATE_VIEW_COMPONENT = 0x6DE680
DEACTIVATE_VIEW_COMPONENT = 0x6DE6B0
FIRST_LOCAL_PLAYER = 0x109A4D0
AVATAR_CAMERA_COMPONENT_ID = 0x1AB5370
AVATAR_VIEW_COMPONENT_ID = 0x1AB5368
GET_AVATAR_COMPONENT = 0x6DE640
SET_CAMERA_VIEWPORT = 0x12DD080
BEGIN_AVATAR_RENDER_NODES = 0x10A2790
CURRENT_AVATAR_RENDER_NODE = 0x10A28B0
NEXT_AVATAR_RENDER_NODE = 0x10A28D0
RELEASE_RENDER_REFERENCE = 0x4AD210
NODE_VISIBLE_IN_SCENE = 0x4BA4C0
ADD_NODE_SCENE = 0x4BA3C0
REMOVE_NODE_SCENE = 0x4BA460
GET_NODE_SCENE_OPACITY = 0x4B1660
SET_NODE_SCENE_OPACITY = 0x4B16B0
MIN_RENDER_OPACITY = 0x15BFD10
GUEST_VISIBILITY_RESTORE_TICKS = 65
UPDATE_POINTER_STATE = 0xF2DB80
GET_CLIENT_RECT = 0x156F360  # User32 import slot
KEYBOARD_TO_AXIS = 0x4A0BB0
KEY_UP = 58
KEY_NUMPAD_CENTER = 61
KEY_RIGHT = 62
KEY_NUMPAD_2 = 69
KEY_NUMPAD_8 = 75
KEY_UNBOUND = 0x69
WORLD_SERVICES = 0x1A5C770
OBJECT_EDITOR_SERVICE_ID = 0x1A6093C
FIND_WORLD_SERVICE = 0xC34000
DISPATCH_SCREEN_INPUT = 0x1241A90
RIBBON_SCREEN_NAME = 0x165D1B4  # RibbonToyBox
SPARK_SCREEN_NAME = 0x165CCD8  # ModeSelect
COPY_SCREEN_PATH = 0x41AD90
SET_SCREEN_PATH = 0x418D50

# Localization keys used by the Toy Box ribbon's Lua legends and movies.
RIBBON_BUTTON_LABELS = (
    "Legend_Place", "Legend_Place_Exit", "Legend_Place_Undo",
    "Legend_Place_PurchaseY", "Legend_Place_Select", "Legend_place_Delete",
    "Legend_Place_Sell", "Legend_Place_MoveRotate", "Legend_Place_Spark",
    "Legend_AddFavorite", "Legend_RemoveFavorite", "Legend_Info", "Legend_Summon",
    "Btn_Legend_StartWave",
    "button_filter", "button_keyZ", "button_left", "stick_left", "button_dpad_large",
)

# Lua registrations for the editor ribbon's controller commands. The native
# handlers cache an XInput device in the virtual controller at offset 0xc.
EDITOR_POINTERS = (
    (0xAB6074, 0xAB5220, EDITOR_BUTTON_DOWN),
    (0xAB60A8, 0xAB54B0, EDITOR_BUTTON_UP),
    (0xAB60D9, 0xAB5820, EDITOR_BUTTON_QUEUE),
)

# These are the stock edit-mode entry points and the two exit commands.
EDITOR_CALLS = tuple(
    (site, OPEN_EDITOR, OPEN_SHARED_EDITOR)
    for site in (0xB4D8C4, 0xB50611, 0xB532AA, 0xB5B794, 0xCDED2D)
) + (
    (0xB50632, SET_EDITOR_MODE, GUARD_EDITOR_MODE),
    (0xB5B7B5, SET_EDITOR_MODE, GUARD_EDITOR_MODE),
) + tuple(
    (site, CLOSE_EDITOR, CLOSE_SHARED_EDITOR)
    for site in (0xB4AB47, 0xB4DA24)
) + tuple(
    (site, PRIMARY_PLAYER, EDITOR_FOCUSED_PLAYER)
    for site in (
        0xED53F8, 0xEDBFAD, 0xEE165C, 0xEE30C4,  # Blueprint and object editor actions
        0xEF368E, 0xEF91C2,  # SetBlueprintObject and SetBlueprintMode
        0xEFCC07,  # Editor command that resolves its avatar through the primary player
    )
) + tuple(
    (site, FIRST_LOCAL_PLAYER, EDITOR_INPUT_PLAYER)
    for site in (
        0xAB57A9,  # Find the ribbon that owns the queued command
        0xAD8D0E,  # Mouse activation for the editor
        0xB0DACA, 0xB0DB11,  # Camera update device and owning ribbon
        0xB17E6F,  # Pointer-based movement
        0xB1EE6D, 0xB1F171,  # Editor controller mode and mouse handling
        0xB21B6C, 0xB2287D, 0xB236D4, 0xB23C99, 0xB246BC,  # Object manipulation
        0xB29C0F, 0xB29C42,  # Camera setup and update callbacks
        0xB2AB3B, 0xB2AB72, 0xB2B734,  # Object positioning and pointer input
        0xF3DAF5, 0xF3DB2E,  # Editor input device and owning ribbon
        0xB19688, 0xB197C6, 0xB1984D,  # Camera input and mouse sensitivity
        0xB1E1B4, 0xB1E29E, 0xB2A318,  # Mouse placement and dragging
    )
) + (
    (0xED8160, PLAYER_VIEWPORT, EDITOR_FOCUSED_VIEW),  # Toy Box performance meter
    (0x10ACADA, DEACTIVATE_VIEW_COMPONENT, KEEP_EDITOR_VIEW_COMPONENT),
    (0x10ACAF6, DEACTIVATE_VIEW_COMPONENT, KEEP_EDITOR_VIEW_COMPONENT),
    (0xF3A96E, UPDATE_POINTER_STATE, EDITOR_MOUSE_POINTER),
) + tuple(
    (site, KEYBOARD_TO_AXIS, EDITOR_KEY_STICK_AXIS)
    for site in (0x4A1EE7, 0x4A1F00, 0x4A1F19, 0x4A1F32)
) + tuple(
    (site, DISPATCH_SCREEN_INPUT, EDITOR_RIBBON_INPUT)
    for site in (0x12471AD, 0x12471E4)
)

# These instructions dispatch the device's keyboard compatibility check or
# transfer the two camera axes into the editor's normal sensitivity pipeline.
EDITOR_INLINE_CALLS = tuple(
    (site, bytes.fromhex("8b108bc88b828c000000ffd0"), EDITOR_MOUSE_DEVICE)
    for site in (
        0xAD8D1B, 0xB0DAD7, 0xB17E7C, 0xB19695, 0xB197D3, 0xB1E1C1,
        0xB1E2AB, 0xB1EE7A, 0xB1F17E, 0xB21B7B, 0xB2288A, 0xB236E1,
        0xB23CA6, 0xB246C9, 0xB29C1C, 0xB2A329, 0xB2AB4C, 0xB2AB83,
        0xB2B741, 0xF3DB11,
    )
) + (
    (0xF3A64A, bytes.fromhex("8b4b108b56048be88b430c"), EDITOR_CAMERA_AXIS),
)


def shared_editor_hooks(code_rva, state_rva, editor_state_rva, *, camera_y_calibration=None):
    from coop_arenas_discs import JOINING_COOP_WORLD
    from coop_guest_join import (
        IS_GUEST_SPAWNING, JOIN_REQUEST_PENDING, PROXY_JOIN_PLAYERS, QUEUED_GUEST_PAD,
        QUEUED_GUEST_PLAYERS, QUEUED_GUEST_ZONE,
    )

    base = code_rva + GET_IMAGE_BASE
    active_players = editor_state_rva + EDITOR_PLAYERS
    avatar = editor_state_rva + EDITOR_AVATAR
    zone = editor_state_rva + EDITOR_ZONE
    owns_request = editor_state_rva + EDITOR_OWNS_REQUEST
    slot = editor_state_rva + EDITOR_SLOT
    partner = editor_state_rva + EDITOR_PARTNER
    closing = editor_state_rva + EDITOR_CLOSING
    moves_view = editor_state_rva + EDITOR_MOVES_VIEW
    visibility_players = editor_state_rva + GUEST_VISIBILITY_PLAYERS
    visibility_zone = editor_state_rva + GUEST_VISIBILITY_ZONE
    visibility_slot = editor_state_rva + GUEST_VISIBILITY_SLOT
    visibility_ticks = editor_state_rva + GUEST_VISIBILITY_TICKS
    players = rva(GAME_PLAYERS)
    zone_manager = rva(ZONE_MANAGER)
    viewport_count = rva(ACTIVE_VIEWPORT_COUNT)
    viewport_owner = state_rva + SHARED_SCREEN_OWNER
    open_depth = editor_state_rva + EDITOR_OPEN_DEPTH
    icon_mode = editor_state_rva + EDITOR_ICON_MODE
    join_scope = state_rva + JOINING_COOP_WORLD

    # Query the existing editor service without creating it. Its list also
    # covers the single-player Spark and object editors.
    blocks_join = f"""
        mov eax, dword ptr [ebx + {open_depth}]
        or eax, dword ptr [ebx + {closing}]
        jnz opening
        mov ecx, dword ptr [ebx + {rva(WORLD_SERVICES)}]
        test ecx, ecx
        jz editor_inactive
        movzx eax, word ptr [ebx + {rva(OBJECT_EDITOR_SERVICE_ID)}]
        push eax
        call {rva(FIND_WORLD_SERVICE)}
        test eax, eax
        jz editor_inactive
        cmp dword ptr [eax + 0xc], 0
        jne opening
    editor_inactive:
        jmp {code_rva + EDITOR_RIBBON_OPEN}
    opening:
        mov eax, 1
        ret
    """

    # The front end can retain the ribbon while its editor component is
    # switching modes. Keep drop-in behind the visible editor in that gap.
    ribbon_open = f"""
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz no_ribbon
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae no_ribbon
        mov ecx, dword ptr [ebx + {rva(FRONTEND_LAYER)}]
        test ecx, ecx
        jz no_ribbon
        push 0
        push eax
        lea eax, [ebx + {rva(RIBBON_SCREEN_NAME)}]
        push eax
        call {rva(FIND_PLAYER_SCREEN)}
        test eax, eax
        setne al
        movzx eax, al
        ret
    no_ribbon:
        xor eax, eax
        ret
    """

    # Preserve the lock across native callbacks that run during editor setup.
    guarded_open = f"""
        push ebx
        call {base}
        inc dword ptr [ebx + {open_depth}]
        push ecx
        call {code_rva + QUEUE_JOIN_ON_EDITOR_OPEN}
        pop ecx
        push dword ptr [esp + 12]
        push dword ptr [esp + 12]
        call {rva(OPEN_EDITOR)}
        dec dword ptr [ebx + {open_depth}]
        pop ebx
        ret 8
    """

    # Snapshot Start before the editor can take focus or change input mode.
    # Start on its own still follows the regular drop-in hold in gameplay.
    queue_join_on_open = f"""
        cmp dword ptr [ebx + {open_depth}], 1
        jne queue_join_done
        push esi
        push edi
        mov esi, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test esi, esi
        jz restore_registers
        lea eax, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [esi], eax
        jne restore_registers
        call {code_rva + CHECK_WORLD}
        test eax, eax
        jz restore_registers
        mov edi, eax
        mov eax, 1
        call {code_rva + CHOOSE_PAD}
        test eax, eax
        js restore_registers
        mov ecx, dword ptr [ebx + {zone_manager}]
        test ecx, ecx
        jz restore_registers
        mov edx, dword ptr [ecx + 0x168]
        mov dword ptr [ebx + {state_rva + QUEUED_GUEST_PLAYERS}], edi
        mov dword ptr [ebx + {state_rva + QUEUED_GUEST_ZONE}], edx
        mov eax, dword ptr [esi + eax*4 + 0x41c]
        mov eax, dword ptr [eax + 0x280]
        inc eax
        mov dword ptr [ebx + {state_rva + QUEUED_GUEST_PAD}], eax
    restore_registers:
        pop edi
        pop esi
    queue_join_done:
        ret
    """

    # A local slot can exist before its avatar is ready. Protect the figure
    # prompt and spawn phase in addition to the earlier controller handoff.
    join_in_progress = f"""
        cmp dword ptr [ebx + {join_scope}], 0
        jne blocks_editor
        cmp byte ptr [ebx + {state_rva + JOIN_REQUEST_PENDING}], 0
        jne blocks_editor
        cmp esi, dword ptr [ebx + {state_rva + PROXY_JOIN_PLAYERS}]
        je blocks_editor
        cmp dword ptr [esi + 0x9c], 1
        jne check_guest_avatar
        cmp dword ptr [ebx + {state_rva + HANDOFF_DRIVER}], 0
        je join_ready
        cmp dword ptr [ebx + {state_rva + HANDOFF_JOINED}], 0
        je blocks_editor
    join_ready:
        xor eax, eax
        ret
    check_guest_avatar:
        call {code_rva + PEER}
        cmp eax, 4
        jae join_ready
        mov ecx, dword ptr [esi + 0xe8]
        imul edx, eax, 0x48
        mov edx, dword ptr [ecx + edx + 0x40]
        test edx, edx
        jz blocks_editor
        jmp {code_rva + IS_GUEST_SPAWNING}
    blocks_editor:
        mov eax, 1
        ret
    """

    # These entry points can switch an existing component into edit mode
    # without going through the native editor constructor.
    guard_editor_mode = f"""
        push ebx
        push esi
        push ecx
        call {base}
        mov esi, dword ptr [ebx + {players}]
        test esi, esi
        jz stock_mode
        call {code_rva + JOIN_BLOCKS_EDITOR}
        test eax, eax
        jz stock_mode
        pop ecx
        pop esi
        pop ebx
        ret 8
    stock_mode:
        pop ecx
        pop esi
        pop ebx
        jmp {rva(SET_EDITOR_MODE)}
    """


    # Keep the primary render viewport during the merge. Removing it also
    # removes its scene reference, which is used by per-scene visibility.
    # Route the opening player's components to the surviving viewport.
    open_editor = f"""
        push ebx
        push esi
        push edi
        push ebp
        push ecx
        call {base}
        call {code_rva + TICK_SHARED_EDITOR}
        cmp dword ptr [ebx + {closing}], 0
        jne ignore_open
        mov esi, dword ptr [ebx + {players}]
        test esi, esi
        jz stock_open
        call {code_rva + JOIN_BLOCKS_EDITOR}
        test eax, eax
        jnz ignore_open
        cmp dword ptr [esi + 0x98], 2
        jne stock_open
        cmp dword ptr [esi + 0x9c], 2
        jne stock_open
        mov edi, dword ptr [esp + 24]
        test edi, edi
        jz stock_open
        push edi
        mov ecx, esi
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, 4
        jae stock_open
        mov ebp, eax
        cmp dword ptr [ebx + {active_players}], esi
        jne start_editor
        cmp dword ptr [ebx + {avatar}], edi
        je stock_open
    ignore_open:
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 8
    start_editor:
        mov ecx, dword ptr [ebx + {zone_manager}]
        test ecx, ecx
        jz stock_open
        mov eax, dword ptr [ecx + 0x168]
        test eax, eax
        jz stock_open
        cmp dword ptr [ebx + {rva(EVENT_BUS)}], 0
        je stock_open
        mov dword ptr [ebx + {active_players}], esi
        mov dword ptr [ebx + {avatar}], edi
        mov dword ptr [ebx + {zone}], eax
        mov dword ptr [ebx + {slot}], ebp
        mov dword ptr [ebx + {visibility_ticks}], 0
        call {code_rva + REMEMBER_EDITOR_ICONS}
        call {code_rva + LOCK_EDITOR_PARTNER}
        cmp dword ptr [ebx + {viewport_owner}], esi
        jne check_viewports
        call {code_rva + CAMERA_TICK}
    check_viewports:
        cmp dword ptr [ebx + {viewport_count}], 2
        jne open_for_owner
        cmp dword ptr [esi + 0xc4], 0
        jne open_for_owner
        push 0
        push ebp
        mov ecx, esi
        call {rva(PLAYER_VIEWPORT)}
        cmp eax, 2
        jae open_for_owner
        mov ebp, eax
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        push 0
        push eax
        mov ecx, esi
        call {rva(PLAYER_VIEWPORT)}
        cmp eax, 2
        jae open_for_owner
        cmp eax, ebp
        setne byte ptr [ebx + {moves_view}]
        mov ebp, eax
        mov dword ptr [ebx + {owns_request}], 1
        push 0
        mov ecx, esp
        lea eax, [ebx + {rva(EDITOR_REQUEST_NAME)}]
        push eax
        call {rva(STRING_INIT)}
        mov eax, esp
        push ebp
        push eax
        mov ecx, esi
        call {rva(ADD_SHARED_SCREEN_REQUEST)}
        mov ecx, esp
        call {rva(STRING_RELEASE)}
        add esp, 4
        call {code_rva + ATTACH_EDITOR_COMPONENTS}
    open_for_owner:
        mov ecx, dword ptr [esp]
        push dword ptr [esp + 28]
        push dword ptr [esp + 28]
        call {code_rva + GUARDED_EDITOR_OPEN}
        push eax
        call {code_rva + CHECK_EDITOR_OPEN}
        pop eax
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret 8
    stock_open:
        pop ecx
        pop ebp
        pop edi
        pop esi
        pop ebx
        jmp {code_rva + GUARDED_EDITOR_OPEN}
    """

    # Finish the native editor while its view and owner are still assigned.
    # Stock split restoration then reactivates both gameplay camera stacks.
    close_editor = f"""
        push ebx
        push ecx
        call {base}
        mov eax, dword ptr [esp + 12]
        test eax, eax
        jz stock_close
        cmp eax, dword ptr [ebx + {avatar}]
        jne queue_stock_close
        cmp dword ptr [ebx + {closing}], 0
        jne ignore_close
        cmp dword ptr [ebx + {active_players}], 0
        jz queue_stock_close
        mov dword ptr [ebx + {closing}], 1
        call {code_rva + QUEUE_GUEST_VISIBILITY}
        mov ecx, dword ptr [esp]
        push dword ptr [esp + 16]
        push dword ptr [esp + 16]
        call {rva(CLOSE_EDITOR)}
        push eax
        call {code_rva + RELEASE_SHARED_EDITOR}
        pop eax
        pop ecx
        pop ebx
        ret 8
    ignore_close:
        xor eax, eax
        pop ecx
        pop ebx
        ret 8
    queue_stock_close:
        call {code_rva + QUEUE_GUEST_VISIBILITY}
    stock_close:
        pop ecx
        pop ebx
        jmp {rva(CLOSE_EDITOR)}
    """

    restore_view = f"""
        cmp dword ptr [ebx + {owns_request}], 0
        je view_restored
        mov dword ptr [ebx + {owns_request}], 0
        test esi, esi
        jz view_restored
        cmp esi, dword ptr [ebx + {players}]
        jne view_restored
        cmp dword ptr [esi + 0xc4], 0
        je view_restored
        cmp dword ptr [ebx + {rva(EVENT_BUS)}], 0
        je view_restored
        call {code_rva + DETACH_EDITOR_COMPONENTS}
        push 0
        mov ecx, esp
        lea eax, [ebx + {rva(EDITOR_REQUEST_NAME)}]
        push eax
        call {rva(STRING_INIT)}
        mov eax, esp
        push eax
        mov ecx, esi
        call {rva(REMOVE_SHARED_SCREEN_REQUEST)}
        mov ecx, esp
        call {rva(STRING_RELEASE)}
        add esp, 4
    view_restored:
        ret
    """

    release = f"""
        push esi
        mov dword ptr [ebx + {closing}], 1
        mov esi, dword ptr [ebx + {active_players}]
        mov dword ptr [ebx + {active_players}], 0
        mov dword ptr [ebx + {zone}], 0
        call {code_rva + RESTORE_EDITOR_VIEW}
        test esi, esi
        jz forget_request
        cmp esi, dword ptr [ebx + {players}]
        jne forget_request
        call {code_rva + UNLOCK_EDITOR_PARTNER}
    forget_request:
        mov dword ptr [ebx + {avatar}], 0
        mov dword ptr [ebx + {partner}], 0
        mov dword ptr [ebx + {moves_view}], 0
        mov dword ptr [ebx + {icon_mode}], 0
        mov dword ptr [ebx + {closing}], 0
        pop esi
        ret
    """

    # On a merged viewport some movie labels are translated using the
    # primary slot. Match the ribbon's keys and use the opener's saved mode.
    labels = code_rva + EDITOR_BUTTON_LABELS
    button_icons = f"""
        mov edx, dword ptr [ebx + {active_players}]
        test edx, edx
        jz stock_icons
        cmp edx, dword ptr [ebx + {players}]
        jne stock_icons
        test eax, eax
        jz stock_icons
        cmp byte ptr [eax], 0x40
        jne read_label
        inc eax
    read_label:
        push esi
        push edi
        mov esi, eax
        lea edi, [ebx + {labels}]
    next_label:
        push edi
        push esi
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        je ribbon_icons
        xor eax, eax
        or ecx, -1
        repne scasb
        cmp byte ptr [edi], 0
        jne next_label
        jmp use_dictionary
    ribbon_icons:
        mov eax, dword ptr [ebx + {icon_mode}]
    finish_icons:
        pop edi
        pop esi
        ret
    use_dictionary:
        xor eax, eax
        jmp finish_icons
    stock_icons:
        xor eax, eax
        ret
    """
    button_labels = b"\0".join(
        label.encode("ascii") for label in RIBBON_BUTTON_LABELS
    ) + b"\0\0"
    button_label_data = ".byte " + ", ".join(str(byte) for byte in button_labels)

    # The stock loader only replaces P1 with the keyboard movie. A merged
    # editor can still use P2H/P2V, so fill all three paths from the opener's mode.
    screen_definition = f"""
        mov eax, dword ptr [ebx + {active_players}]
        test eax, eax
        jz screen_done
        cmp eax, dword ptr [ebx + {players}]
        jne screen_done
        mov eax, dword ptr [ebx + {slot}]
        cmp eax, dword ptr [esi + 0x34]
        jne screen_done
        mov eax, dword ptr [esi + 0xc]
        test eax, eax
        jz screen_done
        lea edx, [ebx + {rva(RIBBON_SCREEN_NAME)}]
        push edx
        push eax
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        jne screen_done
        cmp dword ptr [ebx + {icon_mode}], {EDITOR_KEYBOARD_ICONS}
        jne controller_movie
        lea eax, [ebx + {code_rva + EDITOR_KEYBOARD_MOVIE}]
        push eax
        lea ecx, [esi + 0x18]
        call {rva(SET_SCREEN_PATH)}
        jmp copy_movie
    controller_movie:
        lea eax, [esi + 0x1c]
        push eax
        lea ecx, [esi + 0x18]
        call {rva(COPY_SCREEN_PATH)}
    copy_movie:
        lea eax, [esi + 0x18]
        push eax
        lea ecx, [esi + 0x1c]
        call {rva(COPY_SCREEN_PATH)}
        lea eax, [esi + 0x18]
        push eax
        lea ecx, [esi + 0x20]
        call {rva(COPY_SCREEN_PATH)}
    screen_done:
        ret
    """
    keyboard_movie = ".asciz \"Ribbon/List_Ribbon_togo\""

    # Read the host's input mode before the merge can change focus. With a
    # single pad assigned to the guest, the host's editor is always keyboard.
    remember_icons = f"""
        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, ebp
        jne gamepad_icons
        call {code_rva + READ_MENU_GAMEPAD}
        test eax, eax
        jz keyboard_icons
        mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        mov edx, dword ptr [ecx]
        call dword ptr [edx + 0xb4]
        test al, al
        jz gamepad_icons
    keyboard_icons:
        mov eax, {EDITOR_KEYBOARD_ICONS}
        jmp store_icons
    gamepad_icons:
        mov eax, {EDITOR_GAMEPAD_ICONS}
    store_icons:
        mov dword ptr [ebx + {icon_mode}], eax
        ret
    """

    # Player removal, respawn or world changes can invalidate the editor
    # without going through a UI close command.
    tick = f"""
        cmp dword ptr [ebx + {closing}], 0
        jne tick_done
        call {code_rva + RESTORE_GUEST_VISIBILITY}
        mov ecx, dword ptr [ebx + {active_players}]
        test ecx, ecx
        jz tick_done
        cmp ecx, dword ptr [ebx + {players}]
        jne stale_editor
        cmp dword ptr [ecx + 0x98], 2
        jne stale_editor
        cmp dword ptr [ecx + 0x9c], 2
        jne stale_editor
        mov edx, dword ptr [ebx + {zone_manager}]
        test edx, edx
        jz stale_editor
        mov edx, dword ptr [edx + 0x168]
        cmp edx, dword ptr [ebx + {zone}]
        jne stale_editor
        push dword ptr [ebx + {avatar}]
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, dword ptr [ebx + {slot}]
        jne stale_editor
        jmp {code_rva + BIND_EDITOR_CAMERA}
    tick_done:
        ret
    stale_editor:
        jmp {code_rva + RELEASE_SHARED_EDITOR}
    """

    # The avatar handle can change as the editor hands control back. Record
    # its local player slot and world, then resolve the current avatar per pass.
    queue_guest_visibility = f"""
        push esi
        push edi
        push ebp
        mov edi, eax
        mov esi, dword ptr [ebx + {players}]
        test esi, esi
        jz queued
        cmp dword ptr [esi + 0x98], 2
        jne queued
        cmp dword ptr [esi + 0x9c], 2
        jne queued
        push edi
        mov ecx, esi
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, 4
        jae queued
        mov ebp, eax
        mov ecx, esi
        call {rva(FIRST_LOCAL_PLAYER)}
        cmp eax, 4
        jae queued
        cmp eax, ebp
        je queued
        call {rva(GET_OBJECT_EDITOR)}
        test eax, eax
        jz queued
        mov ecx, eax
        push edi
        call {rva(GET_AVATAR_EDITOR)}
        test eax, eax
        jz queued
        mov eax, dword ptr [ebx + {zone_manager}]
        test eax, eax
        jz queued
        mov eax, dword ptr [eax + 0x168]
        test eax, eax
        jz queued
        mov dword ptr [ebx + {visibility_players}], esi
        mov dword ptr [ebx + {visibility_zone}], eax
        mov dword ptr [ebx + {visibility_slot}], ebp
        mov dword ptr [ebx + {visibility_ticks}], {GUEST_VISIBILITY_RESTORE_TICKS}
    queued:
        pop ebp
        pop edi
        pop esi
        ret
    """

    # Check periodically for a short window after closing, including when
    # the replacement gameplay model only attaches on a later update.
    restore_guest_visibility = f"""
        mov eax, dword ptr [ebx + {visibility_ticks}]
        test eax, eax
        jz visibility_done
        dec eax
        mov dword ptr [ebx + {visibility_ticks}], eax
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz cancel_visibility
        cmp ecx, dword ptr [ebx + {visibility_players}]
        jne cancel_visibility
        cmp dword ptr [ecx + 0x98], 2
        jne cancel_visibility
        cmp dword ptr [ecx + 0x9c], 2
        jne cancel_visibility
        mov edx, dword ptr [ebx + {zone_manager}]
        test edx, edx
        jz cancel_visibility
        mov edx, dword ptr [edx + 0x168]
        cmp edx, dword ptr [ebx + {visibility_zone}]
        jne cancel_visibility
        test al, 7
        jnz visibility_done
        cmp dword ptr [ecx + 0xc4], 0
        jne visibility_done
        cmp dword ptr [ebx + {viewport_count}], 2
        jne visibility_done
        push esi
        push edi
        push ebp
        sub esp, 0x20
        mov esi, ecx
        call {rva(FIRST_LOCAL_PLAYER)}
        cmp eax, 4
        jae finish_visibility
        cmp eax, dword ptr [ebx + {visibility_slot}]
        je finish_visibility
        call {code_rva + GET_RENDER_SCENE}
        test eax, eax
        jz finish_visibility
        mov edi, eax
        mov eax, dword ptr [ebx + {visibility_slot}]
        call {code_rva + GET_RENDER_SCENE}
        test eax, eax
        jz finish_visibility
        cmp eax, edi
        je finish_visibility
        mov ebp, eax
        mov eax, dword ptr [ebx + {visibility_slot}]
        imul eax, eax, 0x48
        mov edx, dword ptr [esi + 0xe8]
        test edx, edx
        jz finish_visibility
        cmp dword ptr [edx + eax + 0xc], 1
        jne finish_visibility
        mov eax, dword ptr [edx + eax + 0x40]
        test eax, eax
        jz finish_visibility
        mov ecx, esp
        push eax
        call {rva(BEGIN_AVATAR_RENDER_NODES)}
        mov ecx, esp
        call {rva(CURRENT_AVATAR_RENDER_NODE)}
        jmp have_node
    next_node:
        mov ecx, esp
        call {rva(NEXT_AVATAR_RENDER_NODE)}
    have_node:
        mov esi, eax
        test esi, esi
        jz release_render_nodes
        call {code_rva + RESTORE_NODE_VISIBILITY}
        jmp next_node
    release_render_nodes:
        lea ecx, [esp + 0x1c]
        call {rva(RELEASE_RENDER_REFERENCE)}
        lea ecx, [esp + 0x18]
        call {rva(RELEASE_RENDER_REFERENCE)}
        lea ecx, [esp + 0x0c]
        call {rva(RELEASE_RENDER_REFERENCE)}
    finish_visibility:
        add esp, 0x20
        pop ebp
        pop edi
        pop esi
    visibility_done:
        ret
    cancel_visibility:
        mov dword ptr [ebx + {visibility_ticks}], 0
        ret
    """

    get_render_scene = """
        mov ecx, esi
        mov edx, dword ptr [ecx]
        push 0
        push eax
        call dword ptr [edx + 0x24]
        test eax, eax
        jz scene_resolved
        mov eax, dword ptr [eax + 0x14]
    scene_resolved:
        ret
    """

    # Match the scene filter and opacity cutoff used by the stock renderer.
    # Change only a host-side restriction on an otherwise visible guest node.
    restore_node_visibility = f"""
        test byte ptr [esi + 0x28], 3
        jnz node_done
        push ebp
        mov ecx, esi
        call {rva(NODE_VISIBLE_IN_SCENE)}
        test al, al
        jz node_done
        sub esp, 8
        push ebp
        mov ecx, esi
        call {rva(GET_NODE_SCENE_OPACITY)}
        fstp dword ptr [esp]
        movss xmm0, dword ptr [esp]
        comiss xmm0, dword ptr [ebx + {rva(MIN_RENDER_OPACITY)}]
        jb finish_node
        push edi
        mov ecx, esi
        call {rva(NODE_VISIBLE_IN_SCENE)}
        test al, al
        jnz restore_opacity
        push edi
        mov ecx, esi
        test byte ptr [esi + 0x28], 0x40
        jz exclude_scene
        call {rva(ADD_NODE_SCENE)}
        jmp restore_opacity
    exclude_scene:
        call {rva(REMOVE_NODE_SCENE)}
    restore_opacity:
        push edi
        mov ecx, esi
        call {rva(GET_NODE_SCENE_OPACITY)}
        fstp dword ptr [esp + 4]
        movss xmm0, dword ptr [esp + 4]
        comiss xmm0, dword ptr [ebx + {rva(MIN_RENDER_OPACITY)}]
        jae finish_node
        push dword ptr [esp]
        push edi
        mov ecx, esi
        call {rva(SET_NODE_SCENE_OPACITY)}
    finish_node:
        add esp, 8
    node_done:
        ret
    """

    # Use the same named control lock as the stock LockOtherPlayerControls
    # command. A separate name lets other menus retain their own locks.
    def partner_control(target):
        return f"""
        push 0
        mov ecx, esp
        lea eax, [ebx + {code_rva + EDITOR_LOCK_NAME}]
        push eax
        call {rva(STRING_INIT)}
        mov eax, esp
        push eax
        push edi
        mov ecx, esi
        call {rva(target)}
        mov ecx, esp
        call {rva(STRING_RELEASE)}
        add esp, 4
        """

    lock = f"""
        push edi
        mov ecx, esi
        push ebp
        call {rva(FIND_OTHER_LOCAL_PLAYER)}
        cmp eax, 4
        jae lock_done
        mov edi, eax
        inc eax
        mov dword ptr [ebx + {partner}], eax
        {partner_control(ADD_PLAYER_CONTROL_LOCK)}
    lock_done:
        pop edi
        ret
    """

    unlock = f"""
        push edi
        mov edi, dword ptr [ebx + {partner}]
        mov dword ptr [ebx + {partner}], 0
        sub edi, 1
        jb unlock_done
        {partner_control(REMOVE_PLAYER_CONTROL_LOCK)}
    unlock_done:
        pop edi
        ret
    """

    # Editor commands that default to the primary player must use the same
    # slot as the editor camera, while other systems keep their usual owner.
    focused_player = f"""
        push ebx
        call {base}
        cmp ecx, dword ptr [ebx + {active_players}]
        jne stock_player
        mov eax, dword ptr [ebx + {slot}]
        pop ebx
        ret
    stock_player:
        pop ebx
        jmp {rva(PRIMARY_PLAYER)}
    """

    focused_view = f"""
        push ebx
        call {base}
        cmp ecx, dword ptr [ebx + {active_players}]
        jne stock_view
        cmp dword ptr [ebx + {owns_request}], 1
        jne stock_view
        cmp dword ptr [ebx + {viewport_count}], 1
        jne stock_view
        mov eax, dword ptr [esp + 8]
        cmp eax, dword ptr [ebx + {slot}]
        jne stock_view
        xor eax, eax
        pop ebx
        ret 8
    stock_view:
        pop ebx
        jmp {rva(PLAYER_VIEWPORT)}
    """

    lock_name = ".byte " + ", ".join(str(byte) for byte in b"LocalMapEditor\0")

    check_open = f"""
        cmp edi, dword ptr [ebx + {avatar}]
        jne check_done
        call {rva(GET_OBJECT_EDITOR)}
        test eax, eax
        jz open_failed
        mov ecx, eax
        push edi
        call {rva(GET_AVATAR_EDITOR)}
        test eax, eax
        jnz check_done
    open_failed:
        jmp {code_rva + RELEASE_SHARED_EDITOR}
    check_done:
        ret
    """

    # Keep the opener's components active if their original view survives.
    # Otherwise let the native merge detach them, then activate them on the
    # surviving view through the same component API as the stock split restore.
    keep_view_component = f"""
        push ebx
        call {base}
        cmp dword ptr [ebx + {owns_request}], 1
        jne deactivate_component
        cmp byte ptr [ebx + {moves_view}], 0
        jne deactivate_component
        cmp esi, dword ptr [ebx + {avatar}]
        jne deactivate_component
        pop ebx
        ret
    deactivate_component:
        pop ebx
        jmp {rva(DEACTIVATE_VIEW_COMPONENT)}
    """

    input_player = f"""
        push ebx
        call {base}
        cmp ecx, dword ptr [ebx + {active_players}]
        jne stock_input_player
        mov eax, dword ptr [ebx + {slot}]
        pop ebx
        ret
    stock_input_player:
        pop ebx
        jmp {rva(FIRST_LOCAL_PLAYER)}
    """

    # Keep the ribbon's cached controller valid only for the native command.
    # Its virtual button fields exist on XInput devices only.
    def ribbon_button(target):
        return f"""
        push ebx
        push esi
        mov esi, ecx
        call {base}
        mov ecx, dword ptr [ebx + {active_players}]
        test ecx, ecx
        jz stock_button
        cmp ecx, dword ptr [ebx + {players}]
        jne stock_button
        mov eax, dword ptr [ebx + {slot}]
        call {code_rva + READ_MENU_GAMEPAD}
        test eax, eax
        jz no_editor_pad
        push dword ptr [esi + 0xc]
        mov dword ptr [esi + 0xc], eax
        push dword ptr [esp + 16]
        mov ecx, esi
        call {rva(target)}
        pop dword ptr [esi + 0xc]
        pop esi
        pop ebx
        ret 4
    no_editor_pad:
        pop esi
        pop ebx
        ret 4
    stock_button:
        mov ecx, esi
        pop esi
        pop ebx
        jmp {rva(target)}
    """

    # Win32 binds movement arrows and numpad camera keys directly, as well as
    # the editor keys. The original update samples the mouse after these axes.
    key_stick_axis = f"""
        push ebx
        push ecx
        call {base}
        cmp byte ptr [ebx + {rva(GAME_USES_WIN32_CONTROLS)}], 0
        je stock_key_axis
        mov eax, dword ptr [ebx + {players}]
        test eax, eax
        jz filter_gameplay_keys
        cmp eax, dword ptr [ebx + {active_players}]
        je clear_axis
        cmp dword ptr [eax + 0x98], 1
        jne filter_gameplay_keys
        cmp dword ptr [eax + 0x9c], 1
        jne filter_gameplay_keys
        mov ecx, dword ptr [ebx + {rva(WORLD_SERVICES)}]
        test ecx, ecx
        jz filter_gameplay_keys
        movzx eax, word ptr [ebx + {rva(OBJECT_EDITOR_SERVICE_ID)}]
        push eax
        call {rva(FIND_WORLD_SERVICE)}
        test eax, eax
        jz filter_gameplay_keys
        cmp dword ptr [eax + 0xc], 0
        je filter_gameplay_keys
    clear_axis:
        pop ecx
        pop ebx
        mov edx, dword ptr [esp + 4]
        mov dword ptr [edx], 0
        ret 12
    filter_gameplay_keys:
        lea eax, [esp + 16]
        lea ecx, [eax + 8]
    check_axis_key:
        mov edx, dword ptr [eax]
        cmp edx, {KEY_UP}
        jb next_axis_key
        cmp edx, {KEY_RIGHT}
        ja check_numpad_camera_key
        cmp edx, {KEY_NUMPAD_CENTER}
        je next_axis_key
        jmp unbind_axis_key
    check_numpad_camera_key:
        sub edx, {KEY_NUMPAD_2}
        cmp edx, {KEY_NUMPAD_8 - KEY_NUMPAD_2}
        ja next_axis_key
        test dl, 1
        jnz next_axis_key
    unbind_axis_key:
        mov dword ptr [eax], {KEY_UNBOUND}
    next_axis_key:
        add eax, 4
        cmp eax, ecx
        jne check_axis_key
    stock_key_axis:
        pop ecx
        pop ebx
        jmp {rva(KEYBOARD_TO_AXIS)}
    """

    # Keep evaluation and event delivery on the guest's logical slot. The
    # ribbon compares controllerIdx with its owner even in one viewport.
    ribbon_input = f"""
        push ebx
        push esi
        mov esi, ecx
        call {base}
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz dispatch_ribbon_input
        cmp ecx, dword ptr [ebx + {active_players}]
        jne dispatch_ribbon_input
        cmp dword ptr [ebx + {slot}], 4
        jae dispatch_ribbon_input
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [ebx + {slot}]
        je dispatch_ribbon_input
        cmp byte ptr [esi + 0x114], 0
        jne dispatch_ribbon_input
        mov eax, dword ptr [esi + 0xc]
        test eax, eax
        jz dispatch_ribbon_input
        lea edx, [ebx + {rva(RIBBON_SCREEN_NAME)}]
        push edx
        push eax
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        je use_guest_input
        lea edx, [ebx + {rva(SPARK_SCREEN_NAME)}]
        push edx
        push dword ptr [esi + 0xc]
        call {rva(COMPARE_STRINGS)}
        add esp, 8
        test eax, eax
        jne dispatch_ribbon_input
    use_guest_input:
        mov eax, dword ptr [ebx + {slot}]
        mov dword ptr [esp + 0x18], 1
        mov dword ptr [esp + 0x1c], eax
        mov dword ptr [esp + 0x20], 0
    dispatch_ribbon_input:
        mov ecx, esi
        pop esi
        pop ebx
        jmp {rva(DISPATCH_SCREEN_INPUT)}
    """

    # Keeping the component active does not reattach its camera stack when
    # the split-screen transition changes the render viewport. Use the same
    # native setter the engine calls when an avatar's camera is activated.
    bind_editor_camera = f"""
        cmp dword ptr [ebx + {owns_request}], 1
        jne camera_bound
        cmp dword ptr [ebx + {viewport_count}], 1
        jne camera_bound
        mov eax, dword ptr [ebx + {rva(VIEWPORTS)}]
        test eax, eax
        jz camera_bound
        mov eax, dword ptr [eax + 0xc]
        test eax, eax
        jz camera_bound
        push esi
        mov esi, eax
        movzx eax, word ptr [ebx + {rva(AVATAR_CAMERA_COMPONENT_ID)}]
        push eax
        push dword ptr [ebx + {avatar}]
        call {rva(GET_AVATAR_COMPONENT)}
        add esp, 8
        test eax, eax
        jz finish_binding
        cmp dword ptr [eax + 0x28], esi
        je finish_binding
        mov ecx, eax
        push esi
        call {rva(SET_CAMERA_VIEWPORT)}
    finish_binding:
        pop esi
    camera_bound:
        ret
    """

    attach_editor_components = f"""
        cmp byte ptr [ebx + {moves_view}], 0
        je attach_done
        lea edx, [ebx + {rva(ACTIVATE_VIEW_COMPONENT)}]
        call {code_rva + UPDATE_EDITOR_COMPONENTS}
        jmp {code_rva + BIND_EDITOR_CAMERA}
    attach_done:
        ret
    """

    # Detach while the shared view is still active, so stock restoration
    # attaches the editor player's components to their restored gameplay view.
    detach_editor_components = f"""
        lea edx, [ebx + {rva(DEACTIVATE_VIEW_COMPONENT)}]
        jmp {code_rva + UPDATE_EDITOR_COMPONENTS}
    """

    update_editor_components = f"""
        push edi
        mov edi, edx
        cmp dword ptr [ebx + {viewport_count}], 1
        jne update_done
        mov ecx, esi
        push dword ptr [ebx + {avatar}]
        call {rva(PLAYER_OF_AVATAR)}
        cmp eax, dword ptr [ebx + {slot}]
        jne update_done
        movzx eax, word ptr [ebx + {rva(AVATAR_CAMERA_COMPONENT_ID)}]
        call update_component
        movzx eax, word ptr [ebx + {rva(AVATAR_VIEW_COMPONENT_ID)}]
        call update_component
    update_done:
        pop edi
        ret
    update_component:
        push eax
        push dword ptr [ebx + {avatar}]
        call {rva(GET_AVATAR_COMPONENT)}
        add esp, 8
        test eax, eax
        jz component_done
        mov ecx, eax
        jmp edi
    component_done:
        ret
    """

    # A standalone keyboard reports false from the compatibility check on
    # the stock hybrid controller. Recognize it while editing, and give the
    # owner's right stick precedence when the owner is using a hybrid pad.
    mouse_device = f"""
        push ebx
        push esi
        mov esi, eax
        call {base}
        cmp dword ptr [ebx + {active_players}], 0
        je stock_device_check
        cmp dword ptr [ebx + {viewport_count}], 1
        jne stock_device_check
        mov ecx, dword ptr [ebx + {active_players}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [ebx + {slot}]
        jne gamepad_device
        mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test ecx, ecx
        jz stock_device_check
        cmp byte ptr [ecx + 0xc5], 0
        jne keyboard_device
        cmp byte ptr [ecx + 0xc9], 0
        jne keyboard_device
        cmp esi, dword ptr [ecx + 0x410]
        je keyboard_device
        mov eax, dword ptr [ebx + {slot}]
        call {code_rva + READ_MENU_GAMEPAD}
        test eax, eax
        jz stock_device_check
        mov edx, dword ptr [eax + 0x40]
        or edx, dword ptr [eax + 0x44]
        and edx, 0x7fffffff
        jnz gamepad_device
        jmp stock_device_check
    keyboard_device:
        mov eax, 1
        jmp device_resolved
    gamepad_device:
        xor eax, eax
    device_resolved:
        pop esi
        pop ebx
        ret
    stock_device_check:
        mov ecx, esi
        pop esi
        pop ebx
        test ecx, ecx
        jz missing_device
        mov edx, dword ptr [ecx]
        jmp dword ptr [edx + 0x8c]
    missing_device:
        xor eax, eax
        ret
    """

    # Supply the editing player's XInput axes to the stock camera action.
    # The following native code still applies inversion, sensitivity and
    # camera constraints. Preserve other device types' existing bindings.
    calibrated_axes = ""
    camera_calibration_hooks = ()
    if camera_y_calibration is not None:
        pad, center, span = camera_y_calibration
        if not 0 <= pad < 4 or not -1.0 < center < 1.0 or not 0.0 < span <= 1.0:
            raise ValueError("Invalid editor camera calibration")
        calibration = code_rva + EDITOR_CAMERA_CALIBRATION
        values = code_rva + EDITOR_CAMERA_CALIBRATION_VALUES
        calibrated_axes = f"""
            cmp dword ptr [eax + 0x280], {pad}
            jne read_stock_pad
            call {calibration}
            jmp axis_resolved
        read_stock_pad:
        """
        # 0x8c and 0x90 are the normalized XInput samples before the game's
        # paired-axis dead zone. Recenter pitch, then apply a radial dead zone.
        calibration_code = f"""
            movss xmm0, dword ptr [eax + 0x8c]
            movss xmm1, dword ptr [eax + 0x90]
            subss xmm1, dword ptr [ebx + {values}]
            mulss xmm1, dword ptr [ebx + {values + 4}]
            maxss xmm1, dword ptr [ebx + {values + 8}]
            minss xmm1, dword ptr [ebx + {values + 12}]
            movaps xmm2, xmm0
            movaps xmm3, xmm1
            mulss xmm2, xmm2
            mulss xmm3, xmm3
            addss xmm2, xmm3
            sqrtss xmm2, xmm2
            comiss xmm2, dword ptr [ebx + {values + 16}]
            jbe centered_stick
            movss xmm3, dword ptr [ebx + {values + 20}]
            mulss xmm3, xmm2
            minss xmm2, dword ptr [ebx + {values + 12}]
            subss xmm2, dword ptr [ebx + {values + 16}]
            divss xmm2, xmm3
            mulss xmm0, xmm2
            mulss xmm1, xmm2
            movd eax, xmm0
            movd ecx, xmm1
            ret
        centered_stick:
            xor eax, eax
            xor ecx, ecx
            ret
        """
        dead_zone = 0.12
        constants = (center, 1.0 / span, -1.0, 1.0, dead_zone, 1.0 - dead_zone)
        values_source = ".long " + ", ".join(str(unpack("<I", pack("<f", v))[0]) for v in constants)
        camera_calibration_hooks = (
            (EDITOR_CAMERA_CALIBRATION, calibration_code), (EDITOR_CAMERA_CALIBRATION_VALUES, values_source),
        )

    camera_axis = f"""
        mov ebp, eax
        push ebx
        call {base}
        cmp dword ptr [ebx + {viewport_count}], 1
        jne stock_axis
        call {code_rva + EDITOR_CAMERA_GAMEPAD}
        test eax, eax
        jz stock_axis
        {calibrated_axes}
        mov edx, dword ptr [eax + 0x40]
        or edx, dword ptr [eax + 0x44]
        and edx, 0x7fffffff
        jz stock_axis
        mov ecx, dword ptr [eax + 0x44]
        mov eax, dword ptr [eax + 0x40]
        jmp axis_resolved
    stock_axis:
        mov edx, dword ptr [esp]
        mov ecx, dword ptr [edx + 0x10]
        mov eax, dword ptr [edx + 0xc]
    axis_resolved:
        mov edx, dword ptr [esi + 4]
        pop ebx
        ret
    """

    # The primary player's menu slot may expose the keyboard while the same
    # player still has a pad. Resolve that pad separately from the local guest.
    editor_camera_gamepad = f"""
        mov ecx, dword ptr [ebx + {players}]
        test ecx, ecx
        jz no_camera_pad
        mov edx, dword ptr [esi + 4]
        mov edx, dword ptr [edx + 4]
        cmp ecx, dword ptr [ebx + {active_players}]
        jne solo_camera_owner
        cmp edx, dword ptr [ebx + {avatar}]
        jne no_camera_pad
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [ebx + {slot}]
        je primary_camera_pad
        mov eax, dword ptr [ebx + {slot}]
        jmp {code_rva + READ_MENU_GAMEPAD}
    solo_camera_owner:
        cmp dword ptr [ecx + 0x9c], 1
        jne no_camera_pad
        push edx
        call {rva(PLAYER_OF_AVATAR)}
    primary_camera_pad:
        cmp eax, 4
        jae no_camera_pad
        mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test ecx, ecx
        jz no_camera_pad
        lea edx, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [ecx], edx
        jne no_camera_pad
        mov dl, byte ptr [ecx + 0xc5]
        or dl, byte ptr [ecx + 0xc9]
        jnz no_camera_pad
        push esi
        mov esi, ecx
        call {code_rva + FIND_PRIMARY_INPUT}
        pop esi
        test eax, eax
        jz no_camera_pad
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne no_camera_pad
        ret
    no_camera_pad:
        xor eax, eax
        ret
    """

    # Restore a missing pointer sample only while the host's editor is in
    # focus. Feed the original drag state machine a primary touch for LMB
    # (object raycast), or a secondary one for RMB (camera rotation).
    mouse_pointer = f"""
        push ebx
        push esi
        push edi
        sub esp, 16
        call {base}
        cmp dword ptr [ebx + {active_players}], 0
        je update_pointer
        cmp dword ptr [ebx + {viewport_count}], 1
        jne update_pointer
        mov eax, dword ptr [esi + 4]
        mov eax, dword ptr [eax + 4]
        cmp eax, dword ptr [ebx + {avatar}]
        jne update_pointer
        cmp byte ptr [edi + 0xc], 0
        je update_pointer
        mov ecx, dword ptr [ebx + {active_players}]
        call {rva(PRIMARY_PLAYER)}
        cmp eax, dword ptr [ebx + {slot}]
        jne update_pointer
        mov edi, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test edi, edi
        jz update_pointer
        mov esi, dword ptr [esp + 32]
        cmp byte ptr [esi + 8], 0
        jne update_pointer
        mov al, byte ptr [edi + 0xc5]
        or al, byte ptr [edi + 0xc9]
        jz update_pointer
        mov eax, dword ptr [edi + 0x200]
        test eax, eax
        jz update_pointer
        mov edx, esp
        push edx
        push eax
        call dword ptr [ebx + {rva(GET_CLIENT_RECT)}]
        test eax, eax
        jz update_pointer
        mov eax, dword ptr [esp + 8]
        mov edx, dword ptr [esp + 12]
        test eax, eax
        jle update_pointer
        test edx, edx
        jle update_pointer
        xorps xmm0, xmm0
        xorps xmm1, xmm1
        cvtsi2ss xmm0, eax
        cvtsi2ss xmm1, edx
        movss xmm2, dword ptr [edi + 0xe4]
        movss xmm3, dword ptr [edi + 0xe8]
        divss xmm2, xmm0
        divss xmm3, xmm1
        xor edx, edx
        cmp byte ptr [edi + 0xc9], 0
        sete dl
        mov byte ptr [esi + 8], 1
        mov byte ptr [esi + 9], dl
        movss dword ptr [esi + 0x18], xmm2
        movss dword ptr [esi + 0x1c], xmm3
        test edx, edx
        jnz update_pointer
        xorps xmm4, xmm4
        xorps xmm5, xmm5
        cvtsi2ss xmm4, dword ptr [edi + 0xdc]
        cvtsi2ss xmm5, dword ptr [edi + 0xe0]
        divss xmm4, xmm0
        divss xmm5, xmm1
        subss xmm2, xmm4
        subss xmm3, xmm5
        movss dword ptr [esi + 0x20], xmm2
        movss dword ptr [esi + 0x24], xmm3
    update_pointer:
        add esp, 16
        pop edi
        pop esi
        pop ebx
        jmp {rva(UPDATE_POINTER_STATE)}
    """
    return (
        (OPEN_SHARED_EDITOR, open_editor),
        (EDITOR_BLOCKS_JOIN, blocks_join), (GUARDED_EDITOR_OPEN, guarded_open),
        (JOIN_BLOCKS_EDITOR, join_in_progress), (QUEUE_JOIN_ON_EDITOR_OPEN, queue_join_on_open),
        (EDITOR_BUTTON_ICONS, button_icons), (EDITOR_BUTTON_LABELS, button_label_data),
        (REMEMBER_EDITOR_ICONS, remember_icons),
        (EDITOR_SCREEN_DEFINITION, screen_definition),
        (EDITOR_KEYBOARD_MOVIE, keyboard_movie),
        (EDITOR_RIBBON_OPEN, ribbon_open), (GUARD_EDITOR_MODE, guard_editor_mode),
        (CLOSE_SHARED_EDITOR, close_editor),
        (RELEASE_SHARED_EDITOR, release),
        (TICK_SHARED_EDITOR, tick),
        (LOCK_EDITOR_PARTNER, lock),
        (UNLOCK_EDITOR_PARTNER, unlock),
        (EDITOR_FOCUSED_PLAYER, focused_player),
        (EDITOR_FOCUSED_VIEW, focused_view),
        (EDITOR_LOCK_NAME, lock_name),
        (CHECK_EDITOR_OPEN, check_open),
        (KEEP_EDITOR_VIEW_COMPONENT, keep_view_component),
        (EDITOR_INPUT_PLAYER, input_player),
        (BIND_EDITOR_CAMERA, bind_editor_camera),
        (DETACH_EDITOR_COMPONENTS, detach_editor_components),
        (RESTORE_EDITOR_VIEW, restore_view),
        (ATTACH_EDITOR_COMPONENTS, attach_editor_components),
        (UPDATE_EDITOR_COMPONENTS, update_editor_components),
        (QUEUE_GUEST_VISIBILITY, queue_guest_visibility),
        (RESTORE_GUEST_VISIBILITY, restore_guest_visibility),
        (GET_RENDER_SCENE, get_render_scene),
        (RESTORE_NODE_VISIBILITY, restore_node_visibility),
        (EDITOR_MOUSE_DEVICE, mouse_device),
        (EDITOR_CAMERA_AXIS, camera_axis),
        (EDITOR_CAMERA_GAMEPAD, editor_camera_gamepad),
        (EDITOR_MOUSE_POINTER, mouse_pointer),
        (EDITOR_KEY_STICK_AXIS, key_stick_axis),
        (EDITOR_RIBBON_INPUT, ribbon_input),
    ) + camera_calibration_hooks + tuple((offset, ribbon_button(target)) for _, target, offset in EDITOR_POINTERS)


def patch_v69_editor_camera(original, *, camera_y_calibration):
    """Apply the camera hooks to the released v69 binary."""
    from hashlib import sha256

    import pefile
    from keystone import KS_ARCH_X86, KS_MODE_32, Ks

    from coop_dungeon_invites import DUNGEON_INVITE_STATE_SIZE
    from coop_guest_join import GUEST_JOIN_STATE_SIZE

    if sha256(original).hexdigest() != "86c0f60236634f2376ff0dc9304be93ac433239acf1e8dcb7a439462ce61a8bb":
        raise ValueError("The executable does not match the released v69 build")

    image = pefile.PE(data=original, fast_load=True)
    sections = {section.Name.rstrip(b"\0"): section for section in image.sections}
    code = sections[b".di2coop"]
    state_rva = sections[b".di2data"].VirtualAddress
    editor_state = state_rva + GUEST_JOIN_STATE_SIZE + DUNGEON_INVITE_STATE_SIZE
    hooks = dict(shared_editor_hooks(code.VirtualAddress, state_rva, editor_state,
                                    camera_y_calibration=camera_y_calibration))
    assembler = Ks(KS_ARCH_X86, KS_MODE_32)
    patched = bytearray(original)
    regions = (
        (EDITOR_CAMERA_GAMEPAD, 0x3300, False),
        (EDITOR_CAMERA_CALIBRATION, EDITOR_CAMERA_CALIBRATION_VALUES, True),
        (EDITOR_CAMERA_CALIBRATION_VALUES, 0x3F80, True),
        (EDITOR_CAMERA_AXIS, EDITOR_MOUSE_POINTER, False),
    )
    for offset, limit, expect_padding in regions:
        start = code.PointerToRawData + offset
        end = code.PointerToRawData + limit
        if expect_padding and original[start:end] != b"\xcc" * (end - start):
            raise ValueError(f"Unexpected data in the camera patch region at {offset:#x}")
        assembled, _ = assembler.asm(hooks[offset], code.VirtualAddress + offset, as_bytes=True)
        if len(assembled) > end - start:
            raise ValueError(f"The camera hook exceeds its reserved space at {offset:#x}")
        patched[start:end] = assembled.ljust(end - start, b"\xcc")
    return bytes(patched)
