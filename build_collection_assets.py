"""Patch the stock presentation archive for the shared Toy Box collection."""

import argparse
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

EXPECTED_SHA256 = "54aed7c324110b6532083f55fd360580dc774353d1c4d87027b866c8156dc9f1"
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
      local first = UI.GetPlayerNumberFromViewport(0)
      local second = UI.GetPlayerNumberFromViewport(1)
      local other = player == first and second or first
      if other >= 0 and UI.GetHandleFromName("VirtualReader", other) ~= UI.INVALID_UI_HANDLE then
        self:CleanupOnCancel()
        return
      end
    end
    self:AddScreen({
      screenName = "VirtualReader",
      playerNum = player,
      attachHandle = UI.containerHandle
    })''')
    return text


def use_shared_profile(text):
    text = replace_once(text, '  needsInput = true\n}', '  needsInput = true,\n  playerBasedInput = true\n}')
    text = replace_once(text, 'function VirtualReader:onEnter()\n', '''function VirtualReader:GetCollectionProfile()
  return self.coopProfile or self.InstanceData.playerNum
end

function VirtualReader:IsCharacterInUseByPartner(character)
  if self.coopPartner == nil then
    return false
  end
  local sku = VirtualReader_GetCurrentAvatarSku(self.coopPartner)
  local avatar = VirtualReaderData:GetAvatarBySku(sku)
  return avatar ~= nil and avatar.Gateway == character
end

function VirtualReader:onEnter()
  local player = self.InstanceData.playerNum
  self.coopProfile = nil
  self.coopPartner = nil
  self.coopGuest = false
  if tonumber(Players_NumLocalPlayers()) == 2 and not System_InFrontEndOld() then
    local first = UI.GetPlayerNumberFromViewport(0)
    local second = UI.GetPlayerNumberFromViewport(1)
    if first >= 0 and second >= 0 and (player == first or player == second) then
      self.coopProfile = first
      self.coopGuest = player == second
      self.coopPartner = self.coopGuest and first or second
    end
  end
''')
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
                        "  for slot = 0, 2 do\n    local selectedId = Players_GetRoundCoin(slot,")
    text = replace_once(text, """  if not self.coopGuest then
    Players_SetHexCoins(self.InstanceData.playerNum, #self.selectedHex, selectedHexCoinIDs[1], selectedHexCoinIDs[2], selectedHexCoinIDs[3])
  end""", """  Players_SetHexCoins(self.InstanceData.playerNum, #self.selectedHex, selectedHexCoinIDs[1], selectedHexCoinIDs[2], selectedHexCoinIDs[3])""")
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
            ("pausemenu.lua", only_one_collection),
            ("virtualreader.lua", use_shared_profile),
            ("cachedscreendata.lua", set_cached_input_mode),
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--guest-costumes", action="store_true", help="share equipped costumes with the second player")
    parser.add_argument("--guest-discs", action="store_true", help="enable separate guest disc selections")
    arguments = parser.parse_args()
    patched = patch_archive(arguments.stock, guest_costumes=arguments.guest_costumes, guest_discs=arguments.guest_discs)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    with arguments.output.open("xb") as output:
        output.write(patched)
    print(hashlib.sha256(patched).hexdigest(), arguments.output)


if __name__ == "__main__":
    main()
