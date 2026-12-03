"""Rebuild the missing Avengers and Guardians PvP records and beacon actors."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from struct import pack, pack_into, unpack_from
import sys
from uuid import NAMESPACE_URL, uuid5
from zipfile import ZipFile

from build_collection_assets import REFERENCE, replace_once


@dataclass(frozen=True)
class Arena:
    mission: str
    tag: str
    challenge_type: str
    uid: int
    position: tuple[float, float, float]
    prerequisite: str | None


PLAYSETS = {
    "avg_nycity_chal": (
        "8077349e43ae988a9839cd223da367a02bcd4197df68cc5a644528cd676fec63",
        Arena("AVG_NYCity_Chal_PVP1", "AVG_ChalBeacon_PVP1", "Avengers_PvP1", 6000,
              (340.6, 102.0, -570.3), "AVG_Side_FrostGiantAttack1 [UID:4976]"),
        Arena("AVG_NYCity_Chal_PVP2", "AVG_ChalBeacon_PVP2", "Avengers_PvP2", 6001,
              (-96.0, 104.8, -214.4), "AVG_MnLn_BossFight [UID:4803]"),
        Arena("AVG_NYCity_Chal_PVP3", "AVG_ChalBeacon_PVP3", "Avengers_PvP3", 6002,
              (-72.4, 262.0, -364.1), None),
    ),
    "gog_knowhere_chal": (
        "52b422254a07eed82956468befb3957af6fffcc681f75686002f2b94f8ec0f35",
        Arena("GOG_Knowhere_Chal_PVP1", "GOG_ChalBeacon_PVP1", "GOTG_PvP1", 6003,
              (-199.8, 51.8, -1374.7), "GOG_Knowhere_Chal_CombatTargets1 [UID:5266]"),
        Arena("GOG_Knowhere_Chal_PVP2", "GOG_ChalBeacon_PVP2", "GOTG_PvP2", 6004,
              (256.4, 14.1, -1325.4), "GOG_KW_Story_ClearSakaaranObstructions [UID:4958]"),
    ),
    "gog_darkaster_chal": (
        "5f06ddd0f78e49859c51ec9626074c6b2e77e8be64368992ef7172ed2f80458e",
        Arena("GOG_DarkAster_Chal_PVP", "GOG_ChalBeacon_PVPDarkAster", "GOTG_PvPDarkAster", 6005,
              (-136.5, 2.0, 972.0), "GOG_DA_Story_FindMissingPieceOnTheDoor [UID:5151]"),
    ),
}


def substitute_bytes(data, old, new):
    if data.count(old) != 1:
        raise ValueError(f"Expected exactly one compiled field {old.hex()}")
    return data.replace(old, new, 1)


class OctContainer:
    """The checked archives store a NUL-delimited string table before their records."""

    def __init__(self, data):
        strings_size, records_size, self.fields = unpack_from("<III", data, 12)
        if data[:4] != b"\x29\x76\x01\x45" or 60 + strings_size + records_size != len(data):
            raise ValueError("Invalid compiled container header")
        self.header = bytearray(data[:60])
        self.strings = data[60:60 + strings_size - 1].split(b"\0")
        self.records = data[60 + strings_size:]

    def field(self, opcode, name):
        return opcode + pack("<H", self.strings.index(name.encode("ascii")))

    def string(self, value):
        data = value.encode("ascii")
        if data not in self.strings:
            self.strings.append(data)
        return pack("<H", self.strings.index(data))

    def next_number(self):
        return max(int(s) for s in self.strings if s.isdigit()) + 1

    def dump(self):
        strings = b"\0".join(self.strings) + b"\0"
        pack_into("<III", self.header, 12, len(strings), len(self.records), self.fields)
        return bytes(self.header) + strings + self.records


def merge_inserts(data, inserts):
    for offset, addition in sorted(inserts, reverse=True):
        data = data[:offset] + addition + data[offset:]
    return data


def arena_uuid(arena, purpose):
    return uuid5(NAMESPACE_URL, f"DisneyInfinity2/{arena.mission}/{purpose}").bytes


def append_oct_beacons(data, source_name, arenas):
    oct_file = OctContainer(data)
    field = oct_file.field
    records = oct_file.records
    short_name = oct_file.string(source_name)
    long_name = oct_file.string("Mission_Root|" + source_name)

    name = field(b"\x0b\x0c", "Name")
    node_name = field(b"\x0b\x0c", "NodeName")
    layouts = (
        ("SubNetwork", b"\x01\x04", "CellPool", name + long_name, 219),
        ("Node", b"\x01\x04", "AssetPool", node_name + short_name, 248),
        ("Asset", b"\x01\x04", "AssociationPool", name + long_name, 22),
        ("Association", b"\x0b\x04", "ExporterDate", node_name + long_name, 28),
    )
    templates = []
    for kind, end_opcode, end_key, expected_name, size in layouts:
        start = records.rindex(field(b"\x05\x08", kind))
        end = records.index(field(end_opcode, end_key), start)
        template = records[start:end]
        if len(template) != size or template[6:12] != expected_name:
            raise ValueError(f"Unexpected stock beacon {kind} record")
        templates.append((end, template))

    subnet_ref = field(b"\x1b\x0c", "SubNetworkRef")
    node_ref = field(b"\x1b\x0c", "SceneTreeNodeRef")
    asset = templates[2][1]
    first_subnet = asset[asset.index(subnet_ref) + 4] + 1
    first_node = asset[asset.index(node_ref) + 4] + 1
    number = oct_file.next_number()
    translation = field(b"\x12\x18", "Translation") + b"\x03"
    matrix = field(b"\x12\x0c", "LocalToParentMatrix") + b"\x10"
    obb = field(b"\x12\x0c", "BoundingOBBCenter") + b"\x03"
    uuid_field = field(b"\x23\x0c", "Uuid") + b"\x10"
    changes = [bytearray() for _ in templates]
    for i, arena in enumerate(arenas):
        short = oct_file.string(arena.tag)
        long = oct_file.string("Mission_Root|" + arena.tag)
        subnet_id = oct_file.string(str(number + 3 * i))
        node_id = oct_file.string(str(number + 3 * i + 1))
        assoc_id = oct_file.string(str(number + 3 * i + 2))
        subnet = bytearray(templates[0][1])
        node = bytearray(templates[1][1])
        asset = bytearray(templates[2][1])
        association = bytearray(templates[3][1])
        subnet[4:6] = asset[4:6] = subnet_id
        node[4:6] = node_id
        association[4:6] = assoc_id
        subnet[10:12] = asset[10:12] = association[10:12] = long
        subnet = bytearray(substitute_bytes(bytes(subnet), field(b"\x0b\x14", "Name") + short_name,
                                             field(b"\x0b\x14", "Name") + short))
        headers = field(b"\x0a\x0c", "HeaderStrings") + b"\x03"
        header_index = subnet.index(headers) + len(headers)
        header_names = subnet[header_index:header_index + 6]
        subnet[header_index:header_index + 6] = substitute_bytes(bytes(header_names), short_name, short)
        pack_into("<3f", subnet, subnet.index(translation) + len(translation), *arena.position)
        node[10:12] = short
        uuid_at = node.index(uuid_field) + len(uuid_field)
        node[uuid_at:uuid_at + 16] = arena_uuid(arena, "scene")
        pack_into("<3f", node, node.index(matrix) + len(matrix) + 48, *arena.position)
        x, y, z = arena.position
        box_at = node.index(obb) + len(obb)
        # A stock beacon's bounding-box center is raised above its ground anchor.
        rise = unpack_from("<f", templates[1][1], box_at + 4)[0] - unpack_from(
            "<f", templates[1][1], node.index(matrix) + len(matrix) + 52)[0]
        pack_into("<3f", node, box_at, x, y + rise, z)
        for record in (asset, association):
            record[record.index(subnet_ref) + 4] = first_subnet + i
            record[record.index(node_ref) + 4] = first_node + i
        for group, record in zip(changes, (subnet, node, asset, association)):
            group.extend(record)

    cell_links = field(b"\x1a\x0c", "LinkedSceneTreeNodeRefs")
    links_at = records.index(cell_links) + len(cell_links)
    links_end = links_at + 1 + records[links_at]
    expected_nodes = bytes(range(2, first_node))
    if records[links_at + 1:links_end] != expected_nodes:
        raise ValueError("Unexpected stock beacon cell links")
    records = merge_inserts(records, [(end, chunk) for (end, _), chunk in zip(templates, changes)]
                            + [(links_end, bytes(range(first_node, first_node + len(arenas))))])
    records = bytearray(records)
    records[links_at + len(changes[0]) + len(changes[1]) + len(changes[2])] += len(arenas)
    oct_file.records = records
    # Each cloned beacon adds 56 records across the four compiled pools.
    oct_file.fields += 56 * len(arenas)
    return oct_file.dump()


def append_mer_actors(data, source_uuid, arenas):
    mer = OctContainer(data)
    records = mer.records
    mnode = mer.field(b"\x05\x08", "MNode")
    node_type = mer.field(b"\x0b\x0c", "Type")
    end = records.index(node_type + mer.string("NameSpaceEnd")) - 6
    at = records.index(source_uuid)
    start = records.rindex(mnode, 0, at)
    uuid_field = mer.field(b"\x23\x0c", "Uuid") + b"\x10"
    actor = records[start:at + len(source_uuid)]
    if start >= end or actor[6:12] != node_type + mer.string("Actor") or actor[12:17] != uuid_field:
        raise ValueError("The template actor is absent from the Meridian graph")
    # Clone the actor declaration only. The Dark Aster template also has
    # death-event links for its Rocket challenge, which are specific to it.
    count_field = mer.field(b"\x1b\x0c", "RootNodeCount")
    count_at = records.index(count_field) + len(count_field)
    ids = mer.next_number()
    added = b"".join(actor[:4] + mer.string(str(ids + i)) + actor[6:].replace(
        source_uuid, arena_uuid(arena, "actor"), 1) for i, arena in enumerate(arenas))
    mer.records = records[:count_at] + bytes([records[count_at] + len(arenas)]) + records[count_at + 1:end] + added + records[end:]
    mer.fields += 3 * len(arenas)
    return mer.dump()


def append_actor_count(data, count):
    result = bytearray(data)
    for offset in range(8, 8 + 12 * unpack_from("<I", data, 4)[0], 12):
        _, start = unpack_from("<II", data, offset + 4)
        if data[start:].split(b"\0", 1)[0] == b"Actor":
            pack_into("<I", result, offset + 4, unpack_from("<I", data, offset + 4)[0] + count)
            return bytes(result)
    raise ValueError("Actor component count not found")


def append_mission_records(data, arenas):
    text = data.decode("ascii")
    start = text.index('MissionType = "Activity"')
    start = text.rindex("\n\t\t{", 0, start)
    end = text.index("\n\t\t},", start) + len("\n\t\t},")
    template = text[start:end]
    mission = re.search(r'MissionName = "([^"]+)"', template).group(1)
    beacon = re.search(r'MissionGiver = "([^"]+)"', template).group(1)
    uid = re.search(r"\n\t\t\tUID = \d+,", template).group(0)
    unlock_at = template.index("\t\t\tUnlocks = ")
    unlock_end = template.index("\t\t\tline = ", unlock_at)
    template = template[:unlock_at] + "{unlock}" + template[unlock_end:]
    added = []
    for arena in arenas:
        gates = []
        if arena.prerequisite:
            gates.append(f'{{ Data = {{ ChallengeName = "{arena.prerequisite}", CompletionCount = 1, '
                         'State = "COMPLETED", Type = "Eval_ChallengeState" } },')
        gates.append(f'{{ Data = {{ Count = 1, Distance = "DefaultBeacon", HideProgress = true, '
                     f'ObjectName = "Player_ALL", ObjectType = "ActorTag", ReverseCheck = false, '
                     f'TargetName = "{arena.tag}", TargetType = "ActorTag", Type = "Eval_ProximityCheck_Actor" }} }},')
        unlock = '\t\t\tUnlocks = { Data = { Type = "Eval_LogicAND" }, Children = {\n'
        unlock += "".join(f"\t\t\t\t{gate}\n" for gate in gates) + "\t\t\t} },\n"
        record = template.replace(mission, arena.mission).replace(beacon, arena.tag)
        record = replace_once(record, uid, f"\n\t\t\tUID = {arena.uid},")
        added.append(replace_once(record, "{unlock}", unlock))
    return (text[:end] + "\n" + "\n".join(added) + text[end:]).encode("ascii")


def restore_playset(archive_name, archive_bytes):
    digest, *arenas = PLAYSETS[archive_name]
    if sha256(archive_bytes).hexdigest() != digest:
        raise ValueError(f"Unexpected stock archive for {archive_name}")
    graph = archive_name + "__missiongraph"
    with ZipFile(BytesIO(archive_bytes)) as archive:
        content = {ext: archive.read(graph + ext) for ext in (".lua", ".ap", ".oct", ".mer", ".mtc")}
        for arena in arenas:
            if b"Eval_Challenge_PvP_Combat" not in archive.read(arena.mission.lower() + ".lua"):
                raise ValueError(f"PvP combat data missing for {arena.mission}")
    ap = content[".ap"].decode("ascii")
    source_name = re.findall(r"^\[([^\]]+)\]", ap, flags=re.MULTILINE)[-1]
    source = ap[ap.rindex("[" + source_name + "]"):]
    actor_id = re.search(r"MeridianActor_Uuid=([A-F0-9]{32})", source).group(1)
    component_id = re.search(r"MG_Activity_Uuid=([A-F0-9]{32})", source).group(1)
    additions = []
    for arena in arenas:
        entry = replace_once(source, "[" + source_name + "]", "[" + arena.tag + "]")
        entry = replace_once(entry, actor_id, arena_uuid(arena, "actor").hex().upper())
        entry = replace_once(entry, component_id, arena_uuid(arena, "activity").hex().upper())
        entry = re.sub(r"(?m)^ActorTagName=\w+", "ActorTagName=" + arena.tag, entry, count=1)
        additions.append(re.sub(r"(?m)^ChallengeType=\w+", "ChallengeType=" + arena.challenge_type, entry, count=1))
    changes = {
        graph + ".lua": append_mission_records(content[".lua"], arenas),
        graph + ".ap": (ap + "".join(additions)).encode("ascii"),
        graph + ".oct": append_oct_beacons(content[".oct"], source_name, arenas),
        graph + ".mer": append_mer_actors(content[".mer"], bytes.fromhex(actor_id), arenas),
        graph + ".mtc": append_actor_count(content[".mtc"], len(arenas)),
    }
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked

    return zip_replace_checked(archive_bytes, changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    patched = restore_playset(args.source.stem, args.source.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(patched)


if __name__ == "__main__":
    main()
