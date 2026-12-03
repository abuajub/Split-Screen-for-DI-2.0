"""Restore the two Spider-Man PvP activities in the Gold Edition mission archive."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

from build_collection_assets import REFERENCE, replace_once


MISSION_GRAPH = "spd_newyork_chal__missiongraph.lua"
GRAPH_SHA256 = "4de0baf0b6860b93ac3dba1f4a8cf310464a7968993515f079233d02b2549169"
WATERFRONT_UID = 5360
STATUE_OF_LIBERTY_UID = 5356
AGENTS_OF_GOBLIN = "SPD_NewYork_Side_SigmaTeam6 [UID:4989]"


def activity_bounds(graph, mission):
    name = graph.index(f'MissionName = "{mission}"')
    start = graph.rindex("\n\t\t{", 0, name)
    end = graph.index("\n\t\t},", name) + len("\n\t\t},")
    return start, end


def restore_spiderman_pvp(archive_data):
    with ZipFile(BytesIO(archive_data)) as archive:
        graph = archive.read(MISSION_GRAPH)
        for mission in ("spd_newyork_chal_pvp1", "spd_newyork_chal_pvp2"):
            archive.getinfo(mission + ".mer")
            if b"Eval_Challenge_PvP_Combat" not in archive.read(mission + ".lua"):
                raise ValueError(f"Missing PvP combat task in {mission}")
    if sha256(graph).hexdigest() != GRAPH_SHA256:
        raise ValueError("The Spider-Man mission graph differs from the verified Gold Edition graph")

    text = graph.decode("utf-8")
    start, end = activity_bounds(text, "SPD_NewYork_Chal_Combat1")

    # Keep the existing Activity schema and proximity rule, and use the original
    # Waterfront beacon and the completion flag for Agents of GOBLIN.
    waterfront = text[start:end]
    waterfront = waterfront.replace("SPD_NewYork_Chal_Combat1", "SPD_NewYork_Chal_PVP2")
    waterfront = waterfront.replace("SPD_ChalBeacon_Combat1", "SPD_ChalBeacon_PVP2")
    waterfront = replace_once(waterfront, "UID = 5353,", f"UID = {WATERFRONT_UID},")
    waterfront = replace_once(
        waterfront,
        "SPD_NewYork_Chal_BU_11 [UID:5453]",
        AGENTS_OF_GOBLIN,
    )
    # WebRace1 starts without a story prerequisite, as does Statue of Liberty.
    start, race_end = activity_bounds(text, "SPD_NewYork_Chal_WebRace1")
    liberty = text[start:race_end]
    liberty = liberty.replace("SPD_NewYork_Chal_WebRace1", "SPD_NewYork_Chal_PVP1")
    liberty = liberty.replace("SPD_ChalBeacon_WebRace1", "SPD_ChalBeacon_PVP1")
    liberty = replace_once(liberty, "UID = 5273,", f"UID = {STATUE_OF_LIBERTY_UID},")
    graph = (text[:end] + "\n\t\t" + waterfront + "\n\t\t" + liberty + text[end:]).encode("utf-8")

    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked

    return zip_replace_checked(archive_data, {MISSION_GRAPH: graph})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    patched = restore_spiderman_pvp(args.source.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(patched)


if __name__ == "__main__":
    main()
