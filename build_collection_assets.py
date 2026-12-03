"""Patch the stock presentation archive for the shared Toy Box collection."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
from struct import pack, pack_into, unpack_from
import sys
from zipfile import ZipFile

EXPECTED_SHA256 = "54aed7c324110b6532083f55fd360580dc774353d1c4d87027b866c8156dc9f1"
READER_MOVIE_SHA256 = "4cda850b797ef87a30a57f489e4a19c9fdf07cf30e30a916281deb9ea99034d7"
CONTROLS_SHA256 = "fcc2bc5132e3e92d94d730ed21d5aeba06942cd21c82d0edc94cc83c8a533990"
REFERENCE = Path.home() / "Downloads" / "infinity-restored-mp-main" / "patcher"


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Unexpected Lua source around {before[:120]!r}")
    return text.replace(before, after, 1)


def center_collection(text):
    return replace_once(text, "\nreturn ContainerData", """
-- The collection is a full-screen overlay. Both opener viewports need its
-- single-player center and its child panels' offsets in each split layout.
local function addCollectionPositions(screen)
  local position = screen.position
  for _, split in ipairs({"vertical", "horizontal"}) do
    position[split] = position[split] or {}
    position[split].view0 = position[split].view0 or position.view0
    position[split].view1 = position[split].view1 or position.view0
  end
  for _, child in pairs(screen.children or {}) do
    addCollectionPositions(child)
  end
end
addCollectionPositions(ContainerData.children.VirtualReader)
return ContainerData""")


def only_one_collection(text):
    text = replace_once(text, '''  elseif self.closeOption == "VirtualReader" then
    self:AddScreen({
      screenName = "VirtualReader",
      playerNum = self.InstanceData.playerNum,
      attachHandle = UI.containerHandle
    })''', '''  elseif self.closeOption == "VirtualReader" then
    local player = self.InstanceData.playerNum
    if tonumber(Players_NumLocalPlayers()) == 2 then
      for _, id in ipairs(ava.splitToTable(Players_GetLocalPlayers(), ",")) do
        local other = tonumber(id)
        if other and other ~= player and UI.GetHandleFromName("VirtualReader", other) ~= UI.INVALID_UI_HANDLE then
          self:CleanupOnCancel()
          return
        end
      end
    end
    self:AddScreen({
      screenName = "VirtualReader",
      playerNum = player,
      attachHandle = UI.containerHandle
    })''')
    return text


def hide_guest_feats(text):
    text = replace_once(text, '''  elseif self.closeOption == "Scn_Pause_Options" then
    self:AddScreen({
      screenName = "InGameSettingsMenu"
    })''', '''  elseif self.closeOption == "Scn_Pause_Options" then
    self:AddScreen({
      screenName = "InGameSettingsMenu",
      playerNum = self.InstanceData.playerNum
    })''')
    return replace_once(text, 'function PauseMenu:BuildList()\n', '''function PauseMenu:AddListButton(id, ...)
  if id == "Scn_ChallengeLog"
      and tonumber(Players_NumLocalPlayers()) == 2
      and not Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
    return
  end
  return MenuBase.AddListButton(self, id, ...)
end

function PauseMenu:BuildList()
''')


def use_local_coop_profile(text, screen):
    return replace_once(text, f'function {screen}:onEnter()\n', f'''function {screen}:GetCollectionProfile()
  return self.coopProfile or self.InstanceData.playerNum
end

function {screen}:IsCharacterInUseByPartner(character)
  if self.coopPartner == nil then
    return false
  end
  local sku = VirtualReader_GetCurrentAvatarSku(self.coopPartner)
  local avatar = VirtualReaderData:GetAvatarBySku(sku)
  return avatar ~= nil and avatar.Gateway == character
end

function {screen}:onEnter()
  local player = self.InstanceData.playerNum
  self.coopProfile = nil
  self.coopPartner = nil
  self.coopGuest = false
  if tonumber(Players_NumLocalPlayers()) == 2 and not System_InFrontEndOld() then
    local localPlayers = ava.splitToTable(Players_GetLocalPlayers(), ",")
    local first, second = tonumber(localPlayers[1]), tonumber(localPlayers[2])
    if first and second and (player == first or player == second) then
      self.coopProfile = Players_IsPlayerFirstLocalPlayer(first) and first or second
      self.coopGuest = player ~= self.coopProfile
      self.coopPartner = player == first and second or first
    end
  end
''')


def use_shared_profile(text):
    text = replace_once(text, '  needsInput = true\n}', '  needsInput = true,\n  playerBasedInput = true\n}')
    text = use_local_coop_profile(text, "VirtualReader")
    text = replace_once(text, 'local curAvatarSKU = VirtualReader_GetCurrentAvatarSku()', 'local curAvatarSKU = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum)')
    text = replace_once(text, '''  print("Virtual Reader: LoadEntitlements\\n")
  self.currentEntitlementTime = 0''', '''  print("Virtual Reader: LoadEntitlements\\n")
  if self.coopGuest then
    self.entitlementsReady = true
    self:BuildMenuOptions(true)
    return
  end
  self.currentEntitlementTime = 0''')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked(id, self.InstanceData.playerNum)\nend\n\nfunction VirtualReader:IsCostumeLocked', 'VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())\nend\n\nfunction VirtualReader:IsCostumeLocked')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked(avatarName, self.InstanceData.playerNum)', 'self:IsAvatarLocked(avatarName)')
    text = replace_once(text, '''      islocked = VirtualReaderData:IsItemLocked(character, self.InstanceData.playerNum)
      return islocked''', '      return self:IsAvatarLocked(character)')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self.InstanceData.playerNum)', 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self:GetCollectionProfile())')
    text = replace_once(text, 'UI_IsProductInCatalog(VirtualReaderData:GetSKUByName(igpName), self.InstanceData.playerNum) then\n      for i = 1, #VirtualReaderData.SourceAvatarData', 'UI_IsProductInCatalog(VirtualReaderData:GetSKUByName(igpName), self:GetCollectionProfile()) then\n      for i = 1, #VirtualReaderData.SourceAvatarData')
    text = replace_once(text, '''  if self.listMode == CHARACTER_LIST then
    if UI_IsWorldAPlayset() then''', '''  if self.listMode == CHARACTER_LIST then
    if self:IsCharacterInUseByPartner(option) then
      Sfx_Play2D("GenericList_Cancel")
      return
    end
    if UI_IsWorldAPlayset() then''')
    text = replace_once(text, '  if (not self:CharacterLocked(self.currentPickedChar)', '  if not self:IsCharacterInUseByPartner(self.currentPickedChar) and (not self:CharacterLocked(self.currentPickedChar)')
    text = replace_once(text, '  SaveLoad_AutoSaveProfile(false, "", "", true, true, true)\n', '  if not self.coopGuest then\n    SaveLoad_AutoSaveProfile(false, "", "", true, true, true)\n  end\n')
    text = replace_once(text, '  Players_SetHexCoins(self.InstanceData.playerNum, #self.selectedHex, selectedHexCoinIDs[1], selectedHexCoinIDs[2], selectedHexCoinIDs[3])', '  if not self.coopGuest then\n    Players_SetHexCoins(self.InstanceData.playerNum, #self.selectedHex, selectedHexCoinIDs[1], selectedHexCoinIDs[2], selectedHexCoinIDs[3])\n  end')
    text = replace_once(text, '  Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])', '  if not self.coopGuest then\n    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])\n  end')
    return text


def share_revive_characters(text):
    text = use_local_coop_profile(text, "Revive")
    text = replace_once(text, 'VirtualReader_GetCurrentAvatarSku()', 'VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum)')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked(id, self.InstanceData.playerNum)', 'VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self.InstanceData.playerNum)', 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self:GetCollectionProfile())')
    text = replace_once(text, '''function Revive:IsIGPValid(igpName)
  if platform''', '''function Revive:IsIGPValid(igpName)
  if self:IsCharacterInUseByPartner(igpName) then
    return false
  end
  if platform''')
    text = replace_once(text, 'UI_IsProductInCatalog(VirtualReaderData:GetSKUByName(igpName), self.InstanceData.playerNum)', 'UI_IsProductInCatalog(VirtualReaderData:GetSKUByName(igpName), self:GetCollectionProfile())')
    text = replace_once(text, '''    if option == "Action" then
      if self:IsAvatarLocked''', '''    if option == "Action" then
      if self:IsCharacterInUseByPartner(self.currentPickedChar) then
        return
      end
      if self:IsAvatarLocked''')
    return replace_once(text, '''function Revive:PickCharacter(option)
  if UI_IsWorldAPlayset() then''', '''function Revive:PickCharacter(option)
  if self:IsCharacterInUseByPartner(option) then
    return
  end
  if UI_IsWorldAPlayset() then''')


def hide_guest_game_tabs(text):
    for method in ("BuildPlaysetList", "BuildToyBoxGameList", "LoadTBXGame", "LaunchTBXGame"):
        signature = f"function VirtualReader:{method}()\n"
        text = replace_once(text, signature, signature + "  if self.coopGuest then\n    return\n  end\n")
    text = replace_once(text, 'function VirtualReader:PurchaseMetaGame(id)\n', '''function VirtualReader:PurchaseMetaGame(id)
  if self.coopGuest then
    return
  end
''')
    text = replace_once(text, '    self:CallFlashFunction("_root.RebuildRibbon")\n', '''    if self.coopGuest then
      self:CallFlashFunction("_root.RebuildRibbon", true)
    else
      self:CallFlashFunction("_root.RebuildRibbon")
    end
''')
    text = replace_once(text, '''  self:Show()
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then''', '''  self:Show()
  if self.coopGuest then
    self:CallFlashFunction("_root.RebuildRibbon", true)
  end
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then''')
    text = replace_once(text, '''  VirtualReader.listModeHelper = VirtualReader.listModeHelper + difference
  if VirtualReader.listModeHelper > table.maxn(VirtualReader.ReaderTabs) then
    VirtualReader.listModeHelper = 1
  elseif VirtualReader.listModeHelper < 1 then
    VirtualReader.listModeHelper = table.maxn(VirtualReader.ReaderTabs)
  end
  self:TabChanged(VirtualReader.ReaderTabs[VirtualReader.listModeHelper])''', '''  local count = self.coopGuest and 3 or #VirtualReader.ReaderTabs
  local index = 1
  for i = 1, count do
    if VirtualReader.ReaderTabs[i] == self.listMode then
      index = i
      break
    end
  end
  self:TabChanged(VirtualReader.ReaderTabs[(index + difference - 1) % count + 1])''')
    return replace_once(text, '''function VirtualReader:TabChanged(option)
  if option ~= self.listMode then''', '''function VirtualReader:TabChanged(option)
  if self.coopGuest and (option == PLAYSET_LIST or option == TOYBOX_GAMES_LIST) then
    return
  end
  if option ~= self.listMode then''')


def hide_guest_mouse_prompt(text):
    return replace_once(text, '    self:UpdateActionPrompt("Scn_ToggleMouse:67")', '''    if tonumber(Players_NumLocalPlayers()) ~= 2 or Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
      self:UpdateActionPrompt("Scn_ToggleMouse:67")
    end''')


def set_cached_input_mode(text):
    return replace_once(text, '''  VirtualReader = {
    ScreenDefinition = {
      SWF = "VirtualReader/VirtualReader",
      layer = "main",
      priority = 0
    }
  },''', '''  VirtualReader = {
    ScreenDefinition = {
      SWF = "VirtualReader/VirtualReader",
      layer = "main",
      priority = 50,
      playerBasedInput = true
    }
  },''')


def separate_guest_costume(text):
    text = replace_once(text, '''function VirtualReader:IsCostumeLocked(id)
  return VirtualReaderData:IsItemLocked(id, self.InstanceData.playerNum)
end''', '''function VirtualReader:IsCostumeLocked(id)
  return VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())
end''')
    text = replace_once(text, '''  self.currentSelection = self.currentPickedChar
  for slot = 0, 2 do
    local selectedId = Players_GetRoundCoin(slot)''', '''  self.currentSelection = self.currentPickedChar
  if self.coopPartner ~= nil then
    self.characterHasCostume = {}
  end
  for slot = 0, 2 do
    local selectedId = Players_GetRoundCoin(slot, self.InstanceData.playerNum)''')
    text = replace_once(text, '''  if not self.coopGuest then
    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])
  end''', '''  if self.coopGuest then
    self:ApplyGuestCostume()
  else
    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])
  end''')
    text = replace_once(text, 'function VirtualReader:GetCostume(id)\n', '''function VirtualReader:ApplyGuestCostume()
  local player = self.InstanceData.playerNum
  local avatar = VirtualReaderData:GetAvatarBySku(VirtualReader_GetCurrentAvatarSku(player))
  if avatar and self.characterHasCostume[avatar.Gateway] then
    local name = self:GetCostume(avatar.Gateway)
    if name ~= "" and not self:IsCostumeLocked(name) then
      local coin = VirtualReaderData:GetRoundCoinByName(name)
      Players_SetRoundCoins(player, 1, coin.id)
      return
    end
  end
  Players_SetRoundCoins(player, 0)
end

function VirtualReader:GetCostume(id)
''')
    return text


def separate_guest_discs(text):
    text = replace_once(text, "local selectedId = Players_GetHexCoin(slot)",
                        "local selectedId = Players_GetHexCoin(slot, self.InstanceData.playerNum)")
    text = replace_once(text, "  for slot = 0, 2 do\n    local selectedId = Players_GetRoundCoin(slot,",
                        "  self.curSelectedRoundCoin = \"\"\n  self.curSelectedHexCoin = \"\"\n"
                        "  self.hexSelectionApplied = false\n"
                        "  for slot = 0, 2 do\n    local selectedId = Players_GetRoundCoin(slot,")
    text = replace_once(text, """  if self.coopGuest then
    self:ApplyGuestCostume()
  else
    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])
  end""", """  Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])""")
    start = text.index("function VirtualReader:ApplyGuestCostume()")
    end = text.index("function VirtualReader:GetCostume(id)", start)
    text = text[:start] + text[end:]
    text = replace_once(text, "Lock_IsLocked(pack.HexCoins[i], self.InstanceData.playerNum)",
                        "Lock_IsLocked(pack.HexCoins[i], self:GetCollectionProfile())")
    text = replace_once(text, "return Lock_IsLocked(hexcoin.displayName, self.InstanceData.playerNum)",
                        "return Lock_IsLocked(hexcoin.displayName, self:GetCollectionProfile())")
    start = text.index("  local selectedHexCoinIDs = {")
    end = text.index("  local selectedRoundCoinIDs = {", start)
    text = text[:start] + """  if not self.hexSelectionApplied then
    self:ApplyHexSelection()
  end
""" + text[end:]
    text = replace_once(text, "function VirtualReader:UpdateHexCoins(coinAdded)\n", """function VirtualReader:ApplyHexSelection()
  local ids = {0, 0, 0}
  for slot = 1, MAX_HEX_COINS do
    local name = self.selectedHex[slot]
    local coin = name and name ~= "" and VirtualReaderData:GetHexCoinByName(name)
    if coin then
      ids[slot] = coin.id
    end
  end
  Players_SetHexCoins(self.InstanceData.playerNum, MAX_HEX_COINS, ids[1], ids[2], ids[3])
  self.hexSelectionApplied = true
end

function VirtualReader:UpdateHexCoins(coinAdded)
  if coinAdded and self.coopPartner ~= nil then
    self:ApplyHexSelection()
  end
""")
    text = replace_once(text, '''    self:UpdateHexCoins()
  elseif self:RemoveCoinFromTable(name, self.selectedRound) then''', '''    if self.coopPartner ~= nil then
      self:ApplyHexSelection()
    end
    self:UpdateHexCoins()
  elseif self:RemoveCoinFromTable(name, self.selectedRound) then''')
    text = replace_once(text, "  elseif self.listMode == HEX_COIN_LIST then\n    local isHexLocked = self:HexLocked(option)",
                        """  elseif self.listMode == HEX_COIN_LIST then
    if not self:CanAddCoopHex(option) then
      Sfx_Play2D("GenericList_Cancel")
      return
    end
    local isHexLocked = self:HexLocked(option)""")
    text = replace_once(text, "function VirtualReader:AddCoin(name, coinTable, maxCoins)", """function VirtualReader:CanAddCoopHex(name)
  if self.coopPartner == nil then
    return true
  end
  local coin = VirtualReaderData:GetHexCoinByName(name)
  if coin == nil or coin.type == "Bundle" then
    return true
  end
  local occupied = 0
  for slot = 0, MAX_HEX_COINS - 1 do
    local id = Players_GetHexCoin(slot, self.coopPartner)
    if id == coin.id then
      return false
    end
    if id and id ~= 0 then
      occupied = occupied + 1
    end
  end
  for _, selected in ipairs(self.selectedHex) do
    if selected ~= "" then
      occupied = occupied + 1
    end
  end
  return occupied < MAX_HEX_COINS
end

function VirtualReader:AddCoin(name, coinTable, maxCoins)""")
    return text


def patch_archive(path, *, guest_costumes=False, guest_discs=False):
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The input is not the verified 2.0 presentation archive")
    changes = {}
    with ZipFile(path) as archive:
        for filename, patch in (
            ("containerdata.lua", center_collection),
            ("pausemenu.lua", lambda source: hide_guest_feats(only_one_collection(source))),
            ("virtualreader.lua", lambda source: hide_guest_game_tabs(use_shared_profile(source))),
            ("revive.lua", share_revive_characters),
            ("cachedscreendata.lua", set_cached_input_mode),
            ("hud_controller_prompts_avatar.lua", hide_guest_mouse_prompt),
        ):
            source = archive.read(filename).decode("utf-8").replace("\r\n", "\n")
            changed = patch(source)
            if filename == "virtualreader.lua" and (guest_costumes or guest_discs):
                changed = separate_guest_costume(changed)
                if guest_discs:
                    changed = separate_guest_discs(changed)
            changes[filename] = changed.replace("\n", "\r\n").encode("utf-8")
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, changes)


def patch_reader_movie(path):
    stock = path.read_bytes()
    with ZipFile(BytesIO(stock)) as archive:
        movie = archive.read("virtualreader.gfx")
    if hashlib.sha256(movie).hexdigest() != READER_MOVIE_SHA256:
        raise ValueError("The input is not the verified 2.0 Virtual Reader movie")

    # The Win32 movie's RebuildRibbon is normally parameterless. Give it
    # an optional Boolean (default false) sent by the guest's Lua screen.
    signature = bytes.fromhex("01 01 08 e5 06 08 01 0a 0a")
    # Bytecode for this.mc_ribbon.<tab>.visible = false. These are public
    # multinames from the verified movie's ActionScript constant pool.
    hide = b"".join(
        bytes.fromhex(f"d0 66 cf 07 66 {tab} 27 61 dd 0e")
        for tab in ("c1 02", "cd 02")  # PlaySetButton, ToyBoxButton
    )
    # Push the new parameter and branch over the two assignments if false.
    extra = b"\xd1\x12" + pack("<I", len(hide))[:3] + hide
    docabc_length = 0xD180
    method = 0x2784C
    locals_count = 0x41BE5
    body_length = 0x41BE8
    return_void = 0x41C33
    result = bytearray(movie)
    patch_costume_button(result)
    result[return_void:return_void] = extra
    result[body_length] += len(extra)
    result[locals_count] = 2
    result[method:method + 5] = signature

    # Add a literal keyboard label to the ABC string pool. Existing indices
    # stay valid, and the pool count keeps its two-byte U30 encoding.
    result[0xD3AC:0xD3AE] = bytes.fromhex("a7 1f")  # 4007 strings
    result[0x22FDB:0x22FDB] = b"\x01X"
    # The standard Win32 screen has its own list of input subscriptions.
    # The Plala list already has DEFAULT_X and uses the same handler.
    pc_keys = b"GN_LST_SELECT,GN_LST_CANCEL,CANCEL,RIGHT,LEFT,LEFT_NOREP,DEFAULT_Y,GN_LST_PAGE_UP,GN_LST_PAGE_DOWN"
    subscribed_keys = pc_keys + b",DEFAULT_X,KEY_X"
    key_offset = result.index(pc_keys)
    if result[key_offset - 1] != len(pc_keys):
        raise ValueError("Unexpected Win32 Virtual Reader input list")
    result[key_offset - 1:key_offset + len(pc_keys)] = bytes([len(subscribed_keys)]) + subscribed_keys
    added = len(result) - len(movie)
    pack_into("<I", result, 4, len(result))
    pack_into("<I", result, docabc_length, unpack_from("<I", movie, docabc_length)[0] + added)
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, {"virtualreader.gfx": bytes(result)})


def patch_costume_button(movie):
    def relative(target, origin):
        return pack("<i", target - origin)[:3]

    def branch(opcode, target, address):
        return bytes([opcode]) + relative(target, address + 4)

    # The original Up handler is Plala-only. Use its slot for keyboard X
    # and send the gamepad's DEFAULT_X to the same handler.
    movie[0x444AA:0x444AC] = bytes.fromhex("f8 0b")  # KeyMap.KEY_X
    movie[0x44541:0x44544] = relative(0x44267, 0x4452A)

    start, end = 0x44268, 0x442F4
    fallback, done = 0x442CC, 0x44547
    code = bytearray()

    def emit(hex_bytes):
        code.extend(bytes.fromhex(hex_bytes))

    def jump(opcode, target):
        code.extend(branch(opcode, target, start + len(code)))

    emit("5d 08 5d d0 03 2c fd 1b 46 d0 03 01 46 08 01")  # Boolean(CallLua("IsCharacterMode"))
    jump(0x12, fallback)
    emit("d0 66 80 03 66 80 10 82 d6")  # var costume = characterInfoBar.characterCostume
    emit("d2 66 fb 0f")  # costume.visible
    jump(0x12, fallback)
    emit("d2 66 81 05 66 fb 0f")  # costume.togglePill.visible, set only for an unlocked disc
    jump(0x12, fallback)
    emit("d2 5d d0 03 2c a6 1a 2c b2 1c 2c 36 46 d0 03 03 96")  # !CallLua("GetItemData", "Costume_Equip", "value")
    emit("4f c1 10 01")  # costume.SetToggleValue(value), including the stock preview event
    jump(0x10, done)

    code.extend(b"\x02" * (fallback - start - len(code)))
    emit("d1 66 fa 0e 60 4b 66 c5 0a")  # event.keyCode, KeyMap.DEFAULT_X
    jump(0x19, 0x4438A)  # keep the old gamepad action without a usable disc
    jump(0x10, done)
    assert start + len(code) <= end
    movie[start:end] = code.ljust(end - start, b"\x02")

    # The label sits on the unlocked toggle and is usable in keyboard mode.
    hint = bytes.fromhex("d0 66 c0 07 2c a6 1f 61 80 07")  # toggleCostumeHint.text = "X"
    movie[0x41194:0x411C7] = hint.ljust(0x411C7 - 0x41194, b"\x02")


def patch_reader_controls(path):
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() != CONTROLS_SHA256:
        raise ValueError("The input is not the verified Win32 controls archive")

    sys.path[:0] = [str(REFERENCE), str(REFERENCE.parent / "recipes" / "control_tables")]
    import xldb
    from game_files import zip_replace_checked

    filename = "user_interface_controls_win32.xldb"
    with ZipFile(BytesIO(stock)) as archive:
        sheets = xldb.parse(archive.read(filename))
    sheet, = sheets
    columns = {title: index for index, title in enumerate(sheet.rows[1])}
    name, action, input_one = (columns[key] for key in ("Name", "Action", "Input1"))
    rows = {row[name]: row for row in sheet.rows[2:]}
    binding = rows["UI_KEY_LEFT"].copy()
    binding[1] = max(row[1] for row in sheet.rows[2:]) + 1
    binding[name] = binding[action] = "UI_KEY_X"
    binding[input_one] = rows["X_Key_Win32"][1]
    sheet.rows.append(binding)
    return zip_replace_checked(stock, {filename: xldb.dumps(sheets)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--guest-costumes", action="store_true", help="share equipped costumes with the second player")
    parser.add_argument("--guest-discs", action="store_true", help="enable separate guest disc selections")
    parser.add_argument("--reader-movie", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="build the companion Virtual Reader movie archive")
    parser.add_argument("--reader-controls", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="bind keyboard X for the Virtual Reader")
    arguments = parser.parse_args()
    patched = patch_archive(arguments.stock, guest_costumes=arguments.guest_costumes, guest_discs=arguments.guest_discs)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    with arguments.output.open("xb") as output:
        output.write(patched)
    print(hashlib.sha256(patched).hexdigest(), arguments.output)
    if arguments.reader_movie:
        stock, movie_output = arguments.reader_movie
        movie = patch_reader_movie(stock)
        movie_output.parent.mkdir(parents=True, exist_ok=True)
        with movie_output.open("xb") as output:
            output.write(movie)
        print(hashlib.sha256(movie).hexdigest(), movie_output)
    if arguments.reader_controls:
        stock, controls_output = arguments.reader_controls
        controls = patch_reader_controls(stock)
        controls_output.parent.mkdir(parents=True, exist_ok=True)
        with controls_output.open("xb") as output:
            output.write(controls)
        print(hashlib.sha256(controls).hexdigest(), controls_output)


if __name__ == "__main__":
    main()
