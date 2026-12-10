"""Build the Toy Box drop-in test from the verified Disney Infinity 2.0 backup."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).with_name("tools")))
from keystone import Ks, KS_ARCH_X86, KS_MODE_32
import pefile


EXPECTED_SHA256 = "77a71b9d0ff7f884822fb81214f9d6da0a187c5d270c23e04bd9700cbe2692b9"
IMAGE_BASE = 0x400000
POLL_SLOT = 0x1695910
PENDING_SLOT = 0x1695914
ORIGINAL_POLL = 0xAA02E0
ORIGINAL_PENDING = 0xABE400
REQUEST_JOIN = 0xABE5D0
REQUEST_JOIN_SLOT = 0x1695908
NATIVE_JOIN_GUARD = 0xE40
GAME_PLAYERS = 0x1A877C4
INPUT_DRIVER = 0x19A4094
ZONE_MANAGER = 0x1A877CC
XINPUT_DEVICE_VTABLE = 0x15BF1BC
WINDOWS_INPUT_VTABLE = 0x15BEBB4
PRIMARY_PLAYER = 0x109A5F0
IS_FRONTEND_WORLD = 0x12343C0
IS_TOY_BOX_WORLD = 0x10B4D40
WORLD_PROPERTY_BOOL = 0x10B4A70
WORLD_IS_INTRO = 0x165D798
FRONTEND_LAYER = 0x1AB493C
PLAYER_PROFILE_MANAGER = 0x1AB4FB8
PENDING_REQUEST_SERVICE = 0x19A2944
GATEWAY = 0x19A2938
GATEWAY_TAG_AT = 0x4845C0
GATEWAY_FIND_TAG = 0x4845E0
GATEWAY_ADD_TAG = 0x48FC00
GATEWAY_REMOVE_TAG = 0x487E70
EVENT_BUS = 0x1A45000
GET_TICK_COUNT_IAT = 0x156F274

# Character IDs from virtualreaderdata.lua in the input build.
IRON_MAN = 1000102
BLACK_WIDOW = 1000109

PENDING_HOOK = 0x200
CHECK_WORLD = 0x300
CALL_WITH_DROPIN = 0x450
GET_IMAGE_BASE = 0x500
PREPARE_FIGURE = 0x600
TRACK_FIGURE = 0x800


def rva(address):
    return address - IMAGE_BASE


def aligned(length, alignment):
    return (length + alignment - 1) & -alignment


def place_figure_asm(state_rva):
    """Emit the native tag add call with EDI = SKU and ESI = gateway."""
    return f"""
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
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz figure_unavailable
        cmp dword ptr [eax + 0x10], 9
        jne figure_unavailable
        cmp dword ptr [eax + 0x14], 1
        jne figure_unavailable
        mov dword ptr [ebx + {state_rva + 8}], eax
        mov dword ptr [ebx + {state_rva + 12}], edi
        mov dword ptr [ebx + {state_rva + 24}], esi
        mov dword ptr [ebx + {state_rva + 20}], 0
        call dword ptr [ebx + {rva(GET_TICK_COUNT_IAT)}]
        mov dword ptr [ebx + {state_rva + 16}], eax
    """


def figure_hooks(state_rva, selected_figure=None):
    # Slots 0 and 1 are the two figure positions. The equipment and disc
    # positions use other slot numbers. A live tag provided by the game takes
    # precedence. The recorded SKU and tag address identify just our own tag.
    own_tag = state_rva + 8
    own_sku = state_rva + 12
    added_at = state_rva + 16
    joined = state_rva + 20
    gateway_owner = state_rva + 24
    event_bus = rva(EVENT_BUS)
    gateway = rva(GATEWAY)
    default_figure = f"""
        mov edi, {IRON_MAN}
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz add_figure
        mov edi, {BLACK_WIDOW}
        push 0
        push edi
        mov ecx, esi
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jnz figure_unavailable

    """
    choose_figure = default_figure
    existing_figure = "jb figure_ready"
    if selected_figure is not None:
        choose_figure = f"""
            mov edi, dword ptr [ebx + {state_rva + selected_figure}]
            cmp edi, 1000000
            jb figure_unavailable
            cmp edi, 2000000
            jae figure_unavailable
            push 0
            push edi
            mov ecx, esi
            call {rva(GATEWAY_FIND_TAG)}
            test eax, eax
            jnz figure_unavailable
        """
        existing_figure = f"""
            jae next_record
            mov edx, dword ptr [ebx + {state_rva + selected_figure}]
            cmp dword ptr [eax + 0x150], edx
            je figure_ready
            jmp figure_unavailable
        """
    prepare = f"""
        push edi
        push esi
        push ebp
        xor ebp, ebp
        mov esi, dword ptr [ebx + {gateway}]
        test esi, esi
        jz figure_unavailable
        cmp dword ptr [ebx + {event_bus}], 0
        je figure_unavailable
        xor edi, edi

    find_p2_tag:
        mov ecx, esi
        push edi
        call {rva(GATEWAY_TAG_AT)}
        cmp dword ptr [eax + 0x10], 0xff
        jne occupied_record
        mov ebp, 1
        jmp next_record

    occupied_record:
        cmp dword ptr [eax + 0x10], 9
        jne next_record
        cmp dword ptr [eax + 0x14], 1
        jne next_record
        cmp dword ptr [eax + 0x150], 1000000
        jb next_record
        cmp dword ptr [eax + 0x150], 2000000
        {existing_figure}

    next_record:
        inc edi
        cmp edi, 12
        jb find_p2_tag
        test ebp, ebp
        jz figure_unavailable

        {choose_figure}

    add_figure:
        {place_figure_asm(state_rva)}

    figure_ready:
        mov eax, 1
        jmp figure_done

    figure_unavailable:
        xor eax, eax

    figure_done:
        pop ebp
        pop esi
        pop edi
        ret
    """

    track = f"""
        cmp dword ptr [ebx + {own_tag}], 0
        je tracking_done
        push esi
        mov esi, dword ptr [ebx + {gateway}]
        cmp esi, dword ptr [ebx + {gateway_owner}]
        jne clear_figure
        mov eax, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test eax, eax
        jz tracking_return
        cmp dword ptr [eax + 0x9c], 2
        jb check_timeout
        mov dword ptr [ebx + {joined}], 1
        jmp tracking_return

    check_timeout:
        cmp dword ptr [eax + 0x9c], 1
        jne tracking_return
        cmp dword ptr [edi + 0x38c], 0
        jne tracking_return
        cmp dword ptr [ebx + {event_bus}], 0
        je tracking_return
        cmp dword ptr [ebx + {joined}], 0
        jne remove_figure
        call dword ptr [ebx + {rva(GET_TICK_COUNT_IAT)}]
        sub eax, dword ptr [ebx + {added_at}]
        cmp eax, 15000
        jb tracking_return

    remove_figure:
        mov ecx, esi
        push 0
        push dword ptr [ebx + {own_sku}]
        call {rva(GATEWAY_FIND_TAG)}
        test eax, eax
        jz clear_figure
        cmp eax, dword ptr [ebx + {own_tag}]
        jne clear_figure
        cmp dword ptr [eax + 0x10], 9
        jne clear_figure
        cmp dword ptr [eax + 0x14], 1
        jne clear_figure
        mov ecx, esi
        push 0
        push dword ptr [ebx + {own_sku}]
        call {rva(GATEWAY_REMOVE_TAG)}

    clear_figure:
        mov dword ptr [ebx + {own_tag}], 0
        mov dword ptr [ebx + {gateway_owner}], 0

    tracking_return:
        pop esi
    tracking_done:
        ret
    """
    return ((PREPARE_FIGURE, prepare), (TRACK_FIGURE, track))


def build_payload(code_rva, state_rva, *, with_figure=False, with_collection=False, isolate_devices=False, strict_slots=False, single_pad=False, arenas_and_discs=False, language_settings=False, player_name_state=None):
    """Each absolute game address is rebased using the actual image base."""
    assembler = Ks(KS_ARCH_X86, KS_MODE_32)
    check_world = code_rva + CHECK_WORLD
    call_with_dropin = code_rva + CALL_WITH_DROPIN
    get_image_base = code_rva + GET_IMAGE_BASE
    watch_figure = f"call {code_rva + TRACK_FIGURE}" if with_figure else ""
    track_camera = ""
    prepare_guest = ""
    resume_guest = ""
    sample_pending = ""
    check_pending_editor = ""
    native_join_guard = ()
    if arenas_and_discs:
        from coop_camera import CAMERA_TICK
        from coop_dungeon_invites import TICK_PRIMARY_INVITE_NOTICE
        track_camera = f"""
            call {code_rva + CAMERA_TICK}
            call {code_rva + TICK_PRIMARY_INVITE_NOTICE}
        """
    remember_pad = ""
    if strict_slots:
        from coop_player_slot import remember_xinput_device
        remember_pad = remember_xinput_device(state_rva)
    prepare_figure = f"""
        call {code_rva + PREPARE_FIGURE}
        test eax, eax
        jz poll_done
        call {check_world}
        test eax, eax
        jz poll_done
    """ if with_figure else ""
    handoff = ""
    choose_device = f"""
        xor ebp, ebp
        mov ecx, 2

    next_device:
        mov eax, dword ptr [esi + ebp*4 + 0x41c]
        test eax, eax
        jz advance_device
        lea edx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
        cmp dword ptr [eax], edx
        jne advance_device
        cmp byte ptr [eax + 0x284], 0
        je advance_device
        dec ecx
        jz second_device

    advance_device:
        inc ebp
        cmp ebp, 11
        jb next_device
        jmp poll_done

    second_device:
        mov ecx, eax
        mov edx, dword ptr [eax]
        push 0
        push 13
        call dword ptr [edx + 0x18]
        test al, al
        jz poll_done
        mov ecx, esi
        mov edx, dword ptr [esi]
        push ebp
        call dword ptr [edx + 0x88]
        test al, al
        jnz poll_done
    """
    if single_pad:
        from coop_single_pad import CHOOSE_PAD, HANDOFF_PAD
        choose_device = f"""
            xor eax, eax
            call {code_rva + CHOOSE_PAD}
            test eax, eax
            js poll_done
            mov ebp, eax
        """
        handoff = f"""
            push eax
            call {code_rva + HANDOFF_PAD}
            test eax, eax
            pop eax
            jz poll_done
        """
    if arenas_and_discs:
        from coop_editor import EDITOR_BLOCKS_JOIN
        from coop_guest_join import (
            BEGIN_GUEST_JOIN, CLEAR_GUEST_REJOIN, JOIN_REQUEST_PENDING, QUEUED_GUEST_PAD, QUEUED_GUEST_PLAYERS,
            QUEUED_GUEST_ZONE, RESUME_GUEST_JOIN,
        )
        from coop_player_slot import FIND_JOIN_PAD, PAD_ID
        from coop_single_pad import CHOOSE_PAD

        queued_pad = state_rva + QUEUED_GUEST_PAD
        queued_players = state_rva + QUEUED_GUEST_PLAYERS
        queued_zone = state_rva + QUEUED_GUEST_ZONE
        resume_guest = f"""
            call {check_world}
            test eax, eax
            jz clear_queued_guest
            mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
            mov edx, dword ptr [ecx + 0x168]
            cmp eax, dword ptr [ebx + {queued_players}]
            jne reset_queued_world
            cmp edx, dword ptr [ebx + {queued_zone}]
            je check_editor
        reset_queued_world:
            mov dword ptr [ebx + {queued_pad}], 0
            mov dword ptr [ebx + {queued_players}], eax
            mov dword ptr [ebx + {queued_zone}], edx
        check_editor:
            call {code_rva + EDITOR_BLOCKS_JOIN}
            test eax, eax
            jz editor_closed
            jmp poll_done

        clear_queued_guest:
            mov dword ptr [ebx + {queued_pad}], 0
            call {rva(IS_FRONTEND_WORLD)}
            test al, al
            jz clear_start_hold
            call {code_rva + CLEAR_GUEST_REJOIN}
        clear_start_hold:
            # Clear any unfinished Start hold through the ordinary picker.
            xor eax, eax
            call {code_rva + CHOOSE_PAD}
            jmp poll_done

        editor_closed:
            mov eax, dword ptr [ebx + {queued_pad}]
            test eax, eax
            jz resume_guest
            mov dword ptr [ebx + {queued_pad}], 0
            mov dword ptr [ebx + {state_rva + PAD_ID}], eax
            call {code_rva + FIND_JOIN_PAD}
            test eax, eax
            jz resume_guest
            mov ebp, edx
            jmp controller_chosen

        resume_guest:
            call {code_rva + RESUME_GUEST_JOIN}
            test eax, eax
            js choose_new_controller
            mov ebp, eax
            jmp controller_chosen
        choose_new_controller:
        """
        sample_pending = f"""
            cmp dword ptr [edi + 0x38c], 0
            setne byte ptr [ebx + {state_rva + JOIN_REQUEST_PENDING}]
        """
        check_pending_editor = f"""
            {sample_pending}
            je check_pending_owner
            call {code_rva + EDITOR_BLOCKS_JOIN}
            test eax, eax
            jnz pending_done
        check_pending_owner:
        """
        # A stock XInput callback can queue a request before the poll transfers
        # the controller. In supported worlds the physical Start poll owns it.
        native_join_guard = ((NATIVE_JOIN_GUARD, f"""
            push ebx
            push esi
            mov esi, ecx
            call {get_image_base}
            call {code_rva + EDITOR_BLOCKS_JOIN}
            test eax, eax
            jnz join_deferred
            mov ecx, dword ptr [ebx + {rva(INPUT_DRIVER)}]
            test ecx, ecx
            jz stock_request
            lea eax, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
            cmp dword ptr [ecx], eax
            jne stock_request
            mov eax, dword ptr [esp + 12]
            cmp eax, 11
            jae stock_request
            mov eax, dword ptr [ecx + eax*4 + 0x41c]
            test eax, eax
            jz stock_request
            lea ecx, [ebx + {rva(XINPUT_DEVICE_VTABLE)}]
            cmp dword ptr [eax], ecx
            jne stock_request
            call {check_world}
            test eax, eax
            jnz join_deferred
        stock_request:
            push dword ptr [esp + 12]
            mov ecx, esi
            call {rva(REQUEST_JOIN)}
            cmp dword ptr [esi + 0x38c], 0
            setne byte ptr [ebx + {state_rva + JOIN_REQUEST_PENDING}]
        join_deferred:
            pop esi
            pop ebx
            ret 4
        """),)
        prepare_guest = f"""
            push eax
            call {code_rva + BEGIN_GUEST_JOIN}
            pop eax
        """
        prepare_figure = ""

    poll_hook = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov edi, ecx
        call {rva(ORIGINAL_POLL)}
        push eax
        call {get_image_base}
        {watch_figure}
        {track_camera}
        {sample_pending}

        cmp dword ptr [edi + 0x38c], 0
        jne poll_done
        mov esi, dword ptr [ebx + {rva(INPUT_DRIVER)}]
        test esi, esi
        jz poll_done
        lea eax, [ebx + {rva(WINDOWS_INPUT_VTABLE)}]
        cmp dword ptr [esi], eax
        jne poll_done
        {resume_guest}
        {choose_device}
    controller_chosen:
        call {check_world}
        test eax, eax
        jz poll_done
        {prepare_figure}
        {remember_pad}
        {handoff}
        {prepare_guest}

        lea edx, [ebx + {rva(REQUEST_JOIN)}]
        call {call_with_dropin}
        {sample_pending}
        mov eax, dword ptr [edi + 0x38c]
        test eax, eax
        jz poll_done
        cmp dword ptr [edi + 0x390], ebp
        jne poll_done
        mov dword ptr [ebx + {state_rva}], edi
        mov dword ptr [ebx + {state_rva + 4}], eax

    poll_done:
        pop eax
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret
    """

    # Process pending requests after the editor releases the screen. Only a
    # request created by this mod gets the temporary drop-in override.
    pending_hook = f"""
        push ebx
        push esi
        push edi
        push ebp
        mov edi, ecx
        call {get_image_base}
        {check_pending_editor}
        cmp dword ptr [ebx + {state_rva}], edi
        jne pending_normal
        mov eax, dword ptr [edi + 0x38c]
        test eax, eax
        jz clear_pending
        cmp dword ptr [ebx + {state_rva + 4}], eax
        jne clear_pending
        call {check_world}
        test eax, eax
        jz clear_pending

        mov ebp, -1
        lea edx, [ebx + {rva(ORIGINAL_PENDING)}]
        call {call_with_dropin}
        mov edx, dword ptr [edi + 0x38c]
        cmp dword ptr [ebx + {state_rva + 4}], edx
        je pending_done
        mov dword ptr [ebx + {state_rva}], 0
        mov dword ptr [ebx + {state_rva + 4}], 0
        jmp pending_done

    clear_pending:
        mov dword ptr [ebx + {state_rva}], 0
        mov dword ptr [ebx + {state_rva + 4}], 0

    pending_normal:
        mov ecx, edi
        call {rva(ORIGINAL_PENDING)}

    pending_done:
        {sample_pending}
        pop ebp
        pop edi
        pop esi
        pop ebx
        ret
    """

    can_join_world = f"""
        push eax
        call {rva(IS_TOY_BOX_WORLD)}
    """
    block_intro = f"""
        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        mov eax, dword ptr [ecx + 0x168]
        lea edx, [ebx + {rva(WORLD_IS_INTRO)}]
        push 0
        push 0
        push eax
        push edx
        call {rva(WORLD_PROPERTY_BOOL)}
        test al, al
        jnz blocked
    """
    selected_figure = None
    enter_join = ""
    leave_join = ""
    if arenas_and_discs:
        from coop_arenas_discs import CHECK_COOP_WORLD, JOINING_COOP_WORLD
        from coop_guest_join import SELECTED_FIGURE
        can_join_world = f"call {code_rva + CHECK_COOP_WORLD}"
        block_intro = ""
        selected_figure = SELECTED_FIGURE
        enter_join = f"inc dword ptr [ebx + {state_rva + JOINING_COOP_WORLD}]"
        leave_join = f"dec dword ptr [ebx + {state_rva + JOINING_COOP_WORLD}]"

    eligible_world = f"""
        push esi
        mov esi, dword ptr [ebx + {rva(GAME_PLAYERS)}]
        test esi, esi
        jz blocked
        cmp dword ptr [esi + 0x98], 1
        jne blocked
        cmp dword ptr [esi + 0x9c], 1
        jne blocked
        cmp dword ptr [esi + 0xe8], 0
        je blocked
        cmp dword ptr [ebx + {rva(FRONTEND_LAYER)}], 0
        je blocked
        cmp dword ptr [ebx + {rva(PLAYER_PROFILE_MANAGER)}], 0
        je blocked
        cmp dword ptr [ebx + {rva(PENDING_REQUEST_SERVICE)}], 0
        je blocked

        mov ecx, esi
        call {rva(PRIMARY_PLAYER)}
        cmp eax, 4
        jae blocked
        imul eax, eax, 0x48
        mov edx, dword ptr [esi + 0xe8]
        cmp dword ptr [edx + eax + 0x40], 0
        je blocked

        mov ecx, dword ptr [ebx + {rva(ZONE_MANAGER)}]
        test ecx, ecx
        jz blocked
        mov eax, dword ptr [ecx + 0x168]
        test eax, eax
        jz blocked
        {can_join_world}
        test al, al
        jz blocked
        call {rva(IS_FRONTEND_WORLD)}
        test al, al
        jnz blocked

        {block_intro}
        mov eax, esi
        pop esi
        ret

    blocked:
        xor eax, eax
        pop esi
        ret
    """

    # EAX is GamePlayers, EDX is the callback and EDI is the game loop.
    # EBP is the controller index, or -1 for the no-argument pending callback.
    temporary_flag = f"""
        push esi
        mov esi, eax
        movzx eax, byte ptr [esi + 0xa0]
        push eax
        mov byte ptr [esi + 0xa0], 1
        mov ecx, edi
        cmp ebp, -1
        je dispatch
        push ebp

    dispatch:
        {enter_join}
        call edx
        {leave_join}
        pop edx
        cmp dword ptr [ebx + {rva(GAME_PLAYERS)}], esi
        jne flag_done
        mov byte ptr [esi + 0xa0], dl

    flag_done:
        pop esi
        ret
    """

    # The call below pushes the runtime address of the following instruction.
    base_helper = f"""
        call image_anchor
    image_anchor:
        pop ebx
        sub ebx, {get_image_base + 5}
        ret
    """

    payload = bytearray()
    functions = (
        (0, poll_hook),
        (PENDING_HOOK, pending_hook),
        (CHECK_WORLD, eligible_world),
        (CALL_WITH_DROPIN, temporary_flag),
        (GET_IMAGE_BASE, base_helper),
    ) + native_join_guard
    if with_figure:
        functions += figure_hooks(state_rva, selected_figure)
    if with_collection:
        from coop_collection_native import collection_hooks
        functions += collection_hooks(
            code_rva, state_rva, strict_slots=strict_slots, single_pad=single_pad,
            remember_figure=arenas_and_discs,
        )
    if isolate_devices:
        from coop_input_devices import device_hook
        functions += (device_hook(
            code_rva, state_rva, strict_slots=strict_slots, single_pad=single_pad,
            editor_mouse=arenas_and_discs,
        ),)
    if strict_slots:
        from coop_player_slot import slot_hooks
        functions += slot_hooks(code_rva, state_rva, single_pad=single_pad)
    if with_collection:
        from coop_collection_native import avatar_input_hooks
        functions += avatar_input_hooks(code_rva, state_rva, guard_guest_spawn=arenas_and_discs)
    if single_pad:
        from coop_single_pad import single_pad_hooks
        functions += single_pad_hooks(code_rva, state_rva, guest_join=arenas_and_discs)
    if arenas_and_discs:
        from coop_arenas_discs import arenas_and_discs_hooks
        from coop_camera import camera_hooks
        from coop_defend import defend_hooks
        from coop_dungeon_invites import (
            DUNGEON_INVITE_STATE_SIZE, dungeon_invite_hooks, dungeon_invite_notice_hook, primary_invite_notice_hooks,
        )
        from coop_editor import shared_editor_hooks
        from coop_guest_join import (
            BACKGROUND_PAUSE_DEPTH, GUEST_JOIN_STATE_SIZE,
            guest_figure_warning_hook, guest_join_hooks, guest_resume_hooks, guest_spawn_hook,
        )
        from coop_menu_input import editor_mouse_hook, menu_input_hooks
        from coop_storage import storage_hooks
        functions += arenas_and_discs_hooks(code_rva, state_rva)
        functions += storage_hooks(code_rva, state_rva)
        invite_state_rva = state_rva + GUEST_JOIN_STATE_SIZE
        editor_state_rva = invite_state_rva + DUNGEON_INVITE_STATE_SIZE
        functions += camera_hooks(code_rva, state_rva, editor_state_rva)
        functions += guest_join_hooks(code_rva, state_rva)
        functions += menu_input_hooks(code_rva, state_rva + BACKGROUND_PAUSE_DEPTH)
        functions += dungeon_invite_hooks(code_rva, invite_state_rva)
        functions += guest_resume_hooks(code_rva, state_rva)
        functions += (guest_spawn_hook(),)
        functions += (editor_mouse_hook(code_rva),)
        functions += (guest_figure_warning_hook(code_rva, state_rva),)
        functions += (dungeon_invite_notice_hook(code_rva),)
        functions += shared_editor_hooks(code_rva, state_rva, editor_state_rva)
        functions += defend_hooks(code_rva)
        functions += primary_invite_notice_hooks(code_rva, invite_state_rva)
    if language_settings:
        from coop_language import language_hooks
        functions += language_hooks(code_rva, get_image_base)
    if player_name_state is not None:
        from coop_player_name import player_name_hooks
        functions += player_name_hooks(code_rva, get_image_base, player_name_state, with_collection=with_collection)
    for offset, source in sorted(functions, key=lambda hook: hook[0]):
        if len(payload) > offset:
            raise ValueError(f"The assembled payload ends at {len(payload):#x}, overlapping the hook at {offset:#x}")
        payload.extend(b"\xcc" * (offset - len(payload)))
        instructions, _ = assembler.asm(source, code_rva + offset, as_bytes=True)
        payload.extend(instructions)
    return bytes(payload)


def write_section(image, offset, name, virtual_size, section_rva, raw_size, raw_offset, flags):
    struct.pack_into(
        "<8sIIIIIIHHI", image, offset, name, virtual_size, section_rva,
        raw_size, raw_offset, 0, 0, 0, 0, flags,
    )


def patch_image(original, *, with_figure=False, with_collection=False, isolate_devices=False, strict_slots=False, single_pad=False, arenas_and_discs=False, language_settings=False, player_name_settings=False):
    if hashlib.sha256(original).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The executable does not match the verified 2.0 build")

    pe = pefile.PE(data=original, fast_load=True)
    header = pe.OPTIONAL_HEADER
    table_end = pe.sections[-1].get_file_offset() + 40
    if table_end + 80 > header.SizeOfHeaders or any(original[table_end:table_end + 80]):
        raise ValueError("There is no free space for the new PE section headers")
    if len(original) != pe.sections[-1].PointerToRawData + pe.sections[-1].SizeOfRawData:
        raise ValueError("Unexpected data follows the original last PE section")
    if header.ImageBase != IMAGE_BASE or not header.DllCharacteristics & 0x40:
        raise ValueError("Unexpected image-base configuration")

    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_BASERELOC"]])
    slots = [(POLL_SLOT, ORIGINAL_POLL, 0), (PENDING_SLOT, ORIGINAL_PENDING, PENDING_HOOK)]
    calls = ()
    inline_calls = ()
    byte_patches = ()
    if arenas_and_discs:
        single_pad = True
    if single_pad:
        from coop_single_pad import KEYBOARD_DEVICE_BRANCH, SINGLE_PAD_CALLS, SINGLE_PAD_INLINE_CALLS, SINGLE_PAD_POINTERS
        slots.extend(SINGLE_PAD_POINTERS)
        calls += SINGLE_PAD_CALLS
        inline_calls += SINGLE_PAD_INLINE_CALLS
        byte_patches = (KEYBOARD_DEVICE_BRANCH,)
        strict_slots = True
    if strict_slots:
        from coop_player_slot import SLOT_POINTER, COSTUME_POINTERS
        slots.append(SLOT_POINTER)
        if not arenas_and_discs:
            slots.extend(COSTUME_POINTERS)
        isolate_devices = True
    if isolate_devices:
        from coop_input_devices import DEVICE_POINTER
        slots.append(DEVICE_POINTER)
        with_collection = True
    if with_collection:
        from coop_collection_native import POINTERS, CALLS, READER_SKU
        if arenas_and_discs:
            from coop_guest_join import READER_JOIN_COMMAND
            slots.extend(
                (site, original, READER_JOIN_COMMAND if target == READER_SKU else target)
                for site, original, target in POINTERS
            )
        else:
            slots.extend(POINTERS)
        calls += CALLS
        with_figure = True
    if arenas_and_discs:
        from coop_arenas_discs import DISC_POINTERS, ARENA_DISC_CALLS
        from coop_camera import CAMERA_CALLS
        from coop_defend import DEFEND_CALLS, DEFEND_INLINE_CALLS
        from coop_dungeon_invites import DUNGEON_INVITE_CALLS, DUNGEON_INVITE_POINTERS
        from coop_editor import EDITOR_CALLS, EDITOR_INLINE_CALLS, EDITOR_POINTERS
        from coop_guest_join import GUEST_JOIN_CALLS, GUEST_JOIN_POINTERS
        from coop_menu_input import MENU_INPUT_CALLS, MENU_INPUT_INLINE_CALLS, MENU_INPUT_POINTERS
        from coop_storage import STORAGE_CALLS
        slots.extend(DISC_POINTERS + GUEST_JOIN_POINTERS + MENU_INPUT_POINTERS + DUNGEON_INVITE_POINTERS)
        slots.extend(EDITOR_POINTERS)
        slots.append((REQUEST_JOIN_SLOT, REQUEST_JOIN, NATIVE_JOIN_GUARD))
        calls += ARENA_DISC_CALLS + CAMERA_CALLS + MENU_INPUT_CALLS + GUEST_JOIN_CALLS + DUNGEON_INVITE_CALLS + EDITOR_CALLS
        calls += STORAGE_CALLS + DEFEND_CALLS
        inline_calls += EDITOR_INLINE_CALLS + MENU_INPUT_INLINE_CALLS + DEFEND_INLINE_CALLS
    if language_settings:
        from coop_language import LANGUAGE_CALLS
        calls += LANGUAGE_CALLS
    if player_name_settings:
        from coop_player_name import PLAYER_NAME_CALLS
        calls += PLAYER_NAME_CALLS
    relocations = {
        entry.rva for block in pe.DIRECTORY_ENTRY_BASERELOC
        for entry in block.entries if entry.type == 3
    }
    for slot, old_target, _ in slots:
        if rva(slot) not in relocations or pe.get_dword_at_rva(rva(slot)) != old_target:
            raise ValueError(f"Unexpected vtable pointer at {slot:#x}")
    for site, old_target, _ in calls:
        if pe.get_data(rva(site), 5) != b"\xe8" + struct.pack("<i", old_target - site - 5):
            raise ValueError(f"Unexpected call at {site:#x}")
    for site, expected, _ in inline_calls:
        if any(address in relocations for address in range(rva(site) - 3, rva(site) + len(expected))):
            raise ValueError(f"An absolute relocation overlaps the inline hook at {site:#x}")
        if pe.get_data(rva(site), len(expected)) != expected:
            raise ValueError(f"Unexpected instructions at {site:#x}")
    for site, expected, _ in byte_patches:
        if pe.get_data(rva(site), len(expected)) != expected:
            raise ValueError(f"Unexpected instructions at {site:#x}")

    code_rva = aligned(header.SizeOfImage, header.SectionAlignment)
    code_pages = 8 if language_settings else 3 if single_pad else 2 if with_collection else 1
    if arenas_and_discs or player_name_settings:
        code_pages = 10
    state_rva = code_rva + code_pages * header.SectionAlignment
    state_size = 28 if with_figure else 8
    if with_collection:
        from coop_collection_native import BLOCK_KEYBOARD
        state_size = BLOCK_KEYBOARD + 4
    if strict_slots:
        from coop_player_slot import STATE_SIZE
        state_size = STATE_SIZE
    if arenas_and_discs:
        from coop_dungeon_invites import DUNGEON_INVITE_STATE_SIZE
        from coop_editor import EDITOR_STATE_SIZE
        from coop_guest_join import GUEST_JOIN_STATE_SIZE
        state_size = GUEST_JOIN_STATE_SIZE + DUNGEON_INVITE_STATE_SIZE + EDITOR_STATE_SIZE
    player_name_state = None
    if player_name_settings:
        from coop_player_name import PLAYER_NAME_STATE_SIZE
        player_name_state = state_rva + state_size
        state_size += PLAYER_NAME_STATE_SIZE

    payload = build_payload(
        code_rva, state_rva, with_figure=with_figure, with_collection=with_collection,
        isolate_devices=isolate_devices, strict_slots=strict_slots, single_pad=single_pad,
        arenas_and_discs=arenas_and_discs, language_settings=language_settings, player_name_state=player_name_state,
    )
    if code_rva + len(payload) > state_rva:
        raise ValueError("The assembled payload overlaps its data section")

    code_raw_size = aligned(len(payload), header.FileAlignment)
    state_raw_size = aligned(state_size, header.FileAlignment)
    code_raw = len(original)
    state_raw = code_raw + code_raw_size
    image = bytearray(original)
    image.extend(payload.ljust(code_raw_size, b"\0"))
    image.extend(bytes(state_raw_size))
    write_section(image, table_end, b".di2coop", len(payload), code_rva, code_raw_size, code_raw, 0x60000020)
    write_section(image, table_end + 40, b".di2data", state_size, state_rva, state_raw_size, state_raw, 0xC0000040)

    def set_header_value(structure, field, value, encoding="<I"):
        struct.pack_into(encoding, image, structure.get_field_absolute_offset(field), value)

    set_header_value(pe.FILE_HEADER, "NumberOfSections", pe.FILE_HEADER.NumberOfSections + 2, "<H")
    set_header_value(header, "SizeOfCode", header.SizeOfCode + code_raw_size)
    set_header_value(header, "SizeOfInitializedData", header.SizeOfInitializedData + state_raw_size)
    set_header_value(header, "SizeOfImage", state_rva + header.SectionAlignment)
    set_header_value(header, "CheckSum", 0)
    for slot, _, offset in slots:
        struct.pack_into("<I", image, pe.get_offset_from_rva(rva(slot)), IMAGE_BASE + code_rva + offset)
    for site, _, offset in calls:
        displacement = code_rva + offset - rva(site) - 5
        struct.pack_into("<i", image, pe.get_offset_from_rva(rva(site)) + 1, displacement)
    for site, expected, offset in inline_calls:
        file_offset = pe.get_offset_from_rva(rva(site))
        displacement = code_rva + offset - rva(site) - 5
        replacement = b"\xe8" + struct.pack("<i", displacement)
        image[file_offset:file_offset + len(expected)] = replacement.ljust(len(expected), b"\x90")
    for site, expected, replacement in byte_patches:
        file_offset = pe.get_offset_from_rva(rva(site))
        image[file_offset:file_offset + len(expected)] = replacement

    patched = pefile.PE(data=bytes(image), fast_load=True)
    set_header_value(header, "CheckSum", patched.generate_checksum())
    return bytes(image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--figure", action="store_true", help="prepare a second virtual figure before joining")
    parser.add_argument("--collection", action="store_true", help="enable the shared collection and isolate player 2 input")
    parser.add_argument("--isolate-devices", action="store_true", help="detach the keyboard from player 2's controller")
    parser.add_argument("--strict-slots", action="store_true", help="bind the joining controller and support player 2 costumes")
    parser.add_argument("--arenas-and-discs", action="store_true", help="enable extended co-op and guest character and disc selections")
    parser.add_argument("--single-pad", action="store_true", help="use 1.0 Start-hold behavior with one or more controllers")
    parser.add_argument("--language-settings", action="store_true", help="restore the language chosen in the main menu at startup")
    parser.add_argument("--player-name-settings", action="store_true", help="store separate display names for the two local players")
    args = parser.parse_args()
    patched = patch_image(
        args.backup.read_bytes(), with_figure=args.figure, with_collection=args.collection,
        isolate_devices=args.isolate_devices, strict_slots=args.strict_slots, single_pad=args.single_pad, arenas_and_discs=args.arenas_and_discs,
        language_settings=args.language_settings,
        player_name_settings=args.player_name_settings,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(patched)
    print(hashlib.sha256(patched).hexdigest(), args.output)


if __name__ == "__main__":
    main()
