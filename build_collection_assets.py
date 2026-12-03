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
GATEWAY_DATA_SHA256 = "494916c0937711498a48891c11e0110c3b4f2221375f19bf2a25edfa30cb9a8b"
CONTROLS_SHA256 = "fcc2bc5132e3e92d94d730ed21d5aeba06942cd21c82d0edc94cc83c8a533990"
CONTROLS_WITH_COSTUME_KEY_SHA256 = "48e7bc099a0973434a2d882cc3a9013d141a2612618d6a911c8298db27e99b46"
REFERENCE = Path.home() / "Downloads" / "infinity-restored-mp-main" / "patcher"

PLAYER_WHEEL_MOVIES = """{
    P1 = "WeaponWheel/WeaponWheel_togo",
    P2H = "WeaponWheel/WeaponWheel",
    P2V = "WeaponWheel/WeaponWheel"
  }"""


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Unexpected Lua source around {before[:120]!r}")
    return text.replace(before, after, 1)


def center_avatar_overlays(text):
    return replace_once(text, "\nreturn ContainerData", """
-- Both opener viewports use the single-player center and the same offsets
-- for child panels of these full-screen overlays.
local function addOverlayPositions(screen)
  local position = screen.position
  for _, split in ipairs({"vertical", "horizontal"}) do
    position[split] = position[split] or {}
    position[split].view0 = position[split].view0 or position.view0
    position[split].view1 = position[split].view1 or position.view0
  end
  for _, child in pairs(screen.children or {}) do
    addOverlayPositions(child)
  end
end
addOverlayPositions(ContainerData.children.VirtualReader)
addOverlayPositions(ContainerData.children.Revive)
if platform == "TARGET_WIN32" then
  ContainerData.children.ToolSelectGrid.position.horizontal = {
    view0 = {0.36, 0.025},
    view1 = {0.36, 0.525}
  }
end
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


def choose_guest_character(text):
    text = replace_once(text, '  VirtualReader.superClass().onEnter(self)\n', '''  self.coopJoining = self.coopGuest and VirtualReader_GetCurrentAvatarSku(player, -1) == 1
  VirtualReader.superClass().onEnter(self)
''')
    text = replace_once(text, '  Pause_PauseGame(self.InstanceData.playerNum, false, false)\n', '''  if self.coopGuest and VirtualReader_GetCurrentAvatarSku(self.coopPartner, -2) == 0 then
    if VirtualReader_GetCurrentAvatarSku(self.coopPartner, -5) == 1 then
      self.coopPausedHost = self.coopPartner
    end
  end
  if self.coopJoining then
    self.coopPausedGuest = VirtualReader_GetCurrentAvatarSku(player, -2) == 0
      and Pause_PauseGame(player, false, false)
  else
    Pause_PauseGame(player, false, false)
  end
''')
    text = replace_once(text, '  local curAvatarSKU = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum)\n', '''  local curAvatarSKU = self.coopJoining and 0 or VirtualReader_GetCurrentAvatarSku(player)
''')
    text = replace_once(text, '  VirtualReader.superClass().onExit(self)\n', '''  VirtualReader.superClass().onExit(self)
  if self.coopPausedGuest then
    Pause_UnPauseFromPausedScreenIfPaused(self.InstanceData.playerNum)
    self.coopPausedGuest = nil
  end
  if self.coopPausedHost ~= nil then
    VirtualReader_GetCurrentAvatarSku(self.coopPausedHost, -6)
    self.coopPausedHost = nil
  end
''')
    text = replace_once(text, '''  if build == "TOYBOX_TOGO" then
    self:CallScreenFunctionByScreenName("social_hub", self.InstanceData.playerNum, "ShowHub")
  end
end
''', '''  if build == "TOYBOX_TOGO" then
    self:CallScreenFunctionByScreenName("social_hub", self.InstanceData.playerNum, "ShowHub")
  end
  if self.coopJoining then
    self:RestoreJoinHelpBubble()
  end
end
''')
    text = replace_once(text, 'function VirtualReader:ExitScreen()\n', '''function VirtualReader:RestoreJoinHelpBubble()
  local player = -1
  if UI.GetHandleFromName("HelpBubble", player) == UI.INVALID_UI_HANDLE then
    player = self.InstanceData.playerNum
  end
  if UI.GetHandleFromName("HelpBubble", player) ~= UI.INVALID_UI_HANDLE then
    self:CallScreenFunctionByScreenName("HelpBubble", player, "ShowAll")
  end
end

function VirtualReader:ExitScreen()
  if self.coopJoining then
    self:RequestExit()
    return
  end
''')
    text = replace_once(text, 'function VirtualReader:CharacterPicked(character)\n', '''function VirtualReader:CharacterPicked(character)
  if self.coopJoining then
    return false
  end
''')
    text = replace_once(text, '  self.currentPickedChar = character\n  local portraitHandle', '''  self.currentPickedChar = character
  if self.coopJoining then
    return
  end
  local portraitHandle''')
    return replace_once(text, '        if not self:CharacterLocked(option) or self:IsCharacterSample(option) then\n', '''        if not self:CharacterLocked(option) or self:IsCharacterSample(option) then
          if self.coopJoining then
            local avatar = self:GetAvailableAvatarData(option)
            if avatar and self:IsIGPValid(option)
                and VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, avatar.sku_id) == 1 then
              self:ExitScreen()
            else
              Sfx_Play2D("GenericList_Cancel")
            end
            return
          end
''')


def use_local_coop_profile(text, screen):
    return replace_once(text, f'function {screen}:onEnter()\n', f'''function {screen}:GetCollectionProfile()
  return self.coopProfile or self.InstanceData.playerNum
end

function {screen}:IsCharacterInUseByPartner(character)
  if self.coopPartner == nil or tonumber(Players_NumLocalPlayers()) ~= 2 then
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


def pause_during_revive(text):
    text = replace_once(text, "function Revive:onEnter()\n", """local revivePauseOwners = 0
local revivePausedPlayers = {}

function Revive:AcquireRevivePause()
  if platform ~= "TARGET_WIN32" or self.ownsRevivePause then
    return
  end
  self.ownsRevivePause = true
  revivePauseOwners = revivePauseOwners + 1
  if revivePauseOwners == 1 then
    for _, id in ipairs(ava.splitToTable(Players_GetLocalPlayers(), ",")) do
      local player = tonumber(id)
      if player and VirtualReader_GetCurrentAvatarSku(player, -2) == 0
          and VirtualReader_GetCurrentAvatarSku(player, -5) == 1 then
        revivePausedPlayers[player] = true
      end
    end
  end
end

function Revive:ReleaseRevivePause()
  if not self.ownsRevivePause then
    return
  end
  self.ownsRevivePause = false
  revivePauseOwners = revivePauseOwners - 1
  if revivePauseOwners == 0 then
    for _, id in ipairs(ava.splitToTable(Players_GetLocalPlayers(), ",")) do
      local player = tonumber(id)
      if player and revivePausedPlayers[player] then
        VirtualReader_GetCurrentAvatarSku(player, -6)
      end
    end
    revivePausedPlayers = {}
  end
end

function Revive:onEnter()
""")
    text = replace_once(text, "  Revive.superClass().onEnter(self)\n", """  Revive.superClass().onEnter(self)
  self:AcquireRevivePause()
""")
    return replace_once(text, "  Revive.superClass().onExit(self)\n", """  Revive.superClass().onExit(self)
  self:ReleaseRevivePause()
""")


def share_revive_characters(text):
    text = use_local_coop_profile(text, "Revive")
    text = replace_once(text, 'VirtualReader_GetCurrentAvatarSku()', 'VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum)')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked(id, self.InstanceData.playerNum)', 'VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())')
    text = replace_once(text, 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self.InstanceData.playerNum)', 'VirtualReaderData:IsItemLocked("IGP_PLAYSET_" .. curPlayset, self:GetCollectionProfile())')
    text = replace_once(text, '  needsInput = true\n}', '  needsInput = true,\n  playerBasedInput = true\n}')
    text = replace_once(text, "function Revive:IsAvatarLocked(id)\n", """function Revive:IsAvatarLocked(id)
  if self:IsCharacterInUseByPartner(id) then
    return true
  end
""")
    text = replace_once(text, "function Revive:IsSampleCharacter(character)\n", """function Revive:IsSampleCharacter(character, ignorePartner)
  if not ignorePartner and self:IsCharacterInUseByPartner(character) then
    return false
  end
""")
    text = replace_once(text, "self:IsSampleCharacter(VirtualReaderData.SourceAvatarData[i].Gateway) == true",
                        "self:IsSampleCharacter(VirtualReaderData.SourceAvatarData[i].Gateway, true) == true")
    text = replace_once(text, "    if (not self:IsAvatarLocked(self.currentPickedChar)",
                        "    if not self:IsCharacterInUseByPartner(self.currentPickedChar)\n"
                        "        and (not self:IsAvatarLocked(self.currentPickedChar)")
    text = replace_once(text, '    self.sparkWalletHandle = self:AddScreen("SparkWallet")', """    self.sparkWalletHandle = self:AddScreen({
      screenName = "SparkWallet",
      playerNum = self.InstanceData.playerNum
    })""")
    text = replace_once(text, '    screenName = "VirtualReaderFilterChooser"\n', """    screenName = "VirtualReaderFilterChooser",
    playerNum = self.InstanceData.playerNum
""")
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
    text = replace_once(text, "function VirtualReader:GetButtonLegend()\n", """function VirtualReader:GetControllerBeingUsed()
  return self.coopGuest or VirtualReader.superClass().GetControllerBeingUsed(self)
end

function VirtualReader:GetCostumeButtonLabel()
  return self:GetControllerBeingUsed() and "@button_x" or "X"
end

function VirtualReader:GetHexSlotLockLabel(slot)
  if self.GetPartnerHexCoin and self:GetPartnerHexCoin(slot + 1) ~= 0 then
    return "@Legend_Placedeco_Occupied"
  end
end

function VirtualReader:GetButtonLegend()
""")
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
    self:CallFlashFunction("_root.SetGamepadLabels", true)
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


def poll_collection_bumpers(text):
    text = replace_once(text, "function VirtualReader:TabChangedHelper(difference)", """function VirtualReader:FocusGained()
  self.collectionHasFocus = true
end

function VirtualReader:FocusLost()
  self.collectionHasFocus = false
end

function VirtualReader:PollCollectionBumpers()
  local buttons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -3)
  local left = buttons % 2 == 1
  local right = buttons >= 2
  local direction = (right and not self.collectionRightHeld and 1 or 0)
                  - (left and not self.collectionLeftHeld and 1 or 0)
  self.collectionLeftHeld = left
  self.collectionRightHeld = right
  if direction ~= 0 and self.collectionHasFocus ~= false then
    self:TabChangedHelper(direction)
  end
end

function VirtualReader:TabChangedHelper(difference)""")
    text = replace_once(text, """  self:Show()
  if self.coopGuest then
    self:CallFlashFunction("_root.RebuildRibbon", true)""", """  self:Show()
  if platform == "TARGET_WIN32" then
    local buttons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -3)
    self.collectionLeftHeld = buttons % 2 == 1
    self.collectionRightHeld = buttons >= 2
    self.collectionBumperTimer = self:ScheduleTimer("REPEAT", 1 / 60, "PollCollectionBumpers")
  end
  if self.coopGuest then
    self:CallFlashFunction("_root.RebuildRibbon", true)""")
    return replace_once(text, "function VirtualReader:onExit()\n", """function VirtualReader:onExit()
  if self.collectionBumperTimer ~= nil then
    self:RemoveTimer(self.collectionBumperTimer)
    self.collectionBumperTimer = nil
  end
""")


def hide_guest_mouse_prompt(text):
    return replace_once(text, '    self:UpdateActionPrompt("Scn_ToggleMouse:67")', '''    if tonumber(Players_NumLocalPlayers()) ~= 2 or Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
      self:UpdateActionPrompt("Scn_ToggleMouse:67")
    end''')


def route_challenge_input_by_player(text):
    text = replace_once(text, '''  priority = 0,
  needsInput = true
}
ChallengeInfo.iconFileDir''', '''  priority = 0,
  needsInput = true,
  playerBasedInput = true
}
ChallengeInfo.iconFileDir''')
    return enable_local_multiplayer_challenges(text)


def enable_local_multiplayer_challenges(text):
    stock_check = '  return platform ~= "TARGET_WIN32" and platform ~= "TARGET_WIN8" or build ~= "TOYBOX_TOGO"'
    return replace_once(text, stock_check, '''  if tonumber(Players_NumLocalPlayers()) == 2 then
    return true
  end
''' + stock_check)


def set_cached_input_mode(text, player_wheel=False):
    paths = PLAYER_WHEEL_MOVIES if player_wheel else """{
    P1 = "WeaponWheel/WeaponWheel",
    P2H = "WeaponWheel/WeaponWheel_togo",
    P2V = "WeaponWheel/WeaponWheel_togo",
    TOGO = "WeaponWheel/WeaponWheel_togo"
  }"""
    paths = paths.replace("\n", "\n    ")
    text = replace_once(text, """  ToolSelect = {
    ScreenDefinition = {
      SWF = "ToolSelect/ToolSelect",
      layer = "main",
      needsInput = true,""", f"""  ToolSelect = {{
    ScreenDefinition = {{
      SWF = {paths},
      layer = "main",
      needsInput = true,
      playerBasedInput = true,""")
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


def equip_tools_for_screen_player(text, player_wheel=False):
    if player_wheel:
        text = replace_once(text, '''  SWF = {
    P1 = "WeaponWheel/WeaponWheel",
    TOGO = "WeaponWheel/WeaponWheel_togo"
  },''', f"  SWF = {PLAYER_WHEEL_MOVIES},")
    else:
        text = replace_once(text, '    P1 = "WeaponWheel/WeaponWheel",\n', """    P1 = "WeaponWheel/WeaponWheel",
    P2H = "WeaponWheel/WeaponWheel_togo",
    P2V = "WeaponWheel/WeaponWheel_togo",
""")
    text = replace_once(text, "  isAvatarUIActive = true,\n", "  isAvatarUIActive = true,\n  playerBasedInput = true,\n")
    text = replace_once(text, "local isMouseShowing = false\n", "")
    text = replace_once(text, """  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then
    self.currActiveItemIndex = -1
    self.currActivePropIndex = -1
  end""", """  self.currActiveItemIndex = 0
  self.currActivePropIndex = 0
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then
    self.currActiveItemIndex = -1
    self.currActivePropIndex = -1
  end""")
    if player_wheel:
        text = replace_once(text, '''  if build == "TOYBOX_TOGO" and (platform == "TARGET_WIN32" or platform == "TARGET_WIN8") and UI_KeyboardUsedLast() then
    UI_ShowCursor()''', '''  if platform == "TARGET_WIN32" and VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -4) == 1 then
    UI_ShowCursor()''')
        text = replace_once(text, '''  if build == "TOYBOX_TOGO" and (platform == "TARGET_WIN32" or platform == "TARGET_WIN8") and isMouseShowing then''',
                            '''  if self.isMouseShowing then''')
        text = replace_once(text, "    isMouseShowing = true\n", "    self.isMouseShowing = true\n")
        text = replace_once(text, "    isMouseShowing = false\n", "    self.isMouseShowing = false\n")
    else:
        text = replace_once(text, 'and UI_KeyboardUsedLast() then\n', """and UI_KeyboardUsedLast()
      and (tonumber(Players_NumLocalPlayers()) ~= 2 or Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum)) then
""")
        text = text.replace("isMouseShowing", "self.isMouseShowing")
    # Keep one data record per wedge so its index matches the native hotbar.
    start = text.index("    if currTool ~= self.defaultItemName and currTool ~= self.defaultPropName then\n")
    end = text.index("  if not activeItemFound then\n", start)
    old = text[start:end]
    body = old.splitlines()[1:-2]
    body = "\n".join(line[2:] for line in body)
    body = body.replace("if not activeItemFound and currTool == currEquipedItem then",
                        'if currTool ~= "" and not activeItemFound and currTool == currEquipedItem then')
    body = body.replace("elseif not activePropFound and currTool == currEquipedProp then",
                        'elseif currTool ~= "" and not activePropFound and currTool == currEquipedProp then')
    text = text[:start] + """    if currTool == self.defaultItemName or currTool == self.defaultPropName then
      currTool = ""
    end
""" + body + "\n  end\n" + text[end:]
    text = replace_once(text, '  self.toolSelectGridHandle = self:AddScreen("ToolSelectGrid")', """  self.toolSelectGridHandle = self:AddScreen({
    screenName = "ToolSelectGrid",
    playerNum = self.InstanceData.playerNum
  })""")
    if text.count("  setTool = setTool or true\n") != 3:
        raise ValueError("Unexpected ToolSelect equip defaults")
    text = text.replace("  setTool = setTool or true\n", "  if setTool == nil then\n    setTool = true\n  end\n")
    text = replace_once(text, """  if currData.name == tool then
    return
  end
  if (self.currentWheelSwapIndex == self.currActiveItemIndex or self.currentWheelSwapIndex == self.currActivePropIndex) and setTool then
    SetActiveTool(self.InstanceData.playerNum, tool)
  end""", """  if not currData or not tool then
    return
  end
  if currData.name == tool then
    self:SetEquippedItem(self.currentWheelSwapIndex, setTool)
    return
  end""")
    text = replace_once(text, """  self:SetEquippedItem(self.currentWheelSwapIndex, setTool)
  self:UpdateItemData(self.currentWheelSwapIndex, tool, setTool)""", """  self:UpdateItemData(self.currentWheelSwapIndex, tool, setTool)
  self:SetEquippedItem(self.currentWheelSwapIndex, setTool)""")
    return replace_once(text, """  if build == "TOYBOX_TOGO" and (self.currActiveItemIndex == option or self.currActivePropIndex == option) then
    return
  end
""", "")


def route_tool_grid_selection(text):
    text = replace_once(text, "ToolSelectGrid.ScreenDefinition.priority = 50\n", """ToolSelectGrid.ScreenDefinition.priority = 50
ToolSelectGrid.ScreenDefinition.playerBasedInput = true
""")
    text = replace_once(text, '''  self.numRows = 3
  self.numColumns = 4
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" or platform == "TARGET_WIN8" or platform == "TARGET_WIN32" then''', '''  self.numRows = 3
  self.numColumns = 4
  local splitPC = platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2
  if not splitPC and (platform == "TARGET_IOS" or platform == "TARGET_ANDROID"
      or platform == "TARGET_WIN8" or platform == "TARGET_WIN32") then''')
    text = replace_once(text, "function ToolSelectGrid:GetSubHeaderClasses()\n", """function ToolSelectGrid:UseMouseHover()
  return not (platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2
    and not Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum))
end

function ToolSelectGrid:UseMouseWheel()
  if not self:UseMouseHover() then
    return false
  end
end

function ToolSelectGrid:GetControllerBeingUsed()
  return not self:UseMouseHover() or ToolSelectGrid.superClass().GetControllerBeingUsed(self)
end

function ToolSelectGrid:GetSubHeaderClasses()
""")
    text = replace_once(text, "        id = v,\n", "        id = v,\n        sourceIndex = i,\n")
    text = replace_once(text, '"OnToolSelectGridExit", id)', '"OnToolSelectGridExit")')
    text = replace_once(text, '"SetGridSelection", id)', '"SetGridSelection", self.listData[id].sourceIndex)')
    return replace_once(text, '"SetGridSelection", index)', '"SetGridSelection", self.listData[index].sourceIndex)')


def add_screen_cursor_requests(text):
    return replace_once(text, "\nreturn BaseMenu", """
function BaseMenu:RequestPlayerCursor()
  if self.playerCursorRequested then
    return
  end
  if platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2 then
    local screen = self
    while screen do
      local player = screen.InstanceData and screen.InstanceData.playerNum
      if player and player >= 0 then
        if not Players_IsPlayerFirstLocalPlayer(player) then
          return
        end
        break
      end
      screen = screen.parent
    end
  end
  UI_ShowCursor()
  self.playerCursorRequested = true
end

function BaseMenu:ReleasePlayerCursor()
  if self.playerCursorRequested then
    UI_HideCursor()
    self.playerCursorRequested = nil
  end
end

return BaseMenu""")


def use_screen_cursor_requests(text):
    return text.replace("UI_ShowCursor()", "self:RequestPlayerCursor()").replace("UI_HideCursor()", "self:ReleasePlayerCursor()")


def release_leaderboard_cursor(text):
    return replace_once(use_screen_cursor_requests(text), "function Leaderboard:onExit()\n", """function Leaderboard:onExit()
  self:ReleasePlayerCursor()
""")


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
    text = replace_once(text, "        self:AddCoin(option, self.selectedHex, MAX_HEX_COINS)",
                        "        self.selectedHex[slot + 1] = option")
    text = replace_once(text, "  for slot = 0, 2 do\n    local selectedId = Players_GetRoundCoin(slot,",
                        "  self.curSelectedRoundCoin = \"\"\n  self.curSelectedHexCoin = \"\"\n"
                        "  self.hexSelectionApplied = false\n"
                        "  for slot = 0, 2 do\n    local selectedId = Players_GetRoundCoin(slot,")
    text = replace_once(text, """  if self.coopGuest then
    self:ApplyGuestCostume()
  else
    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])
  end""", """  if not self.coopGuest or tonumber(Players_NumLocalPlayers()) == 2 then
    Players_SetRoundCoins(self.InstanceData.playerNum, #self.selectedRound, selectedRoundCoinIDs[1], selectedRoundCoinIDs[2], selectedRoundCoinIDs[3], selectedRoundCoinIDs[4])
  end""")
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
    start = text.index("function VirtualReader:UpdateHexCoins(coinAdded)")
    end = text.index("function VirtualReader:GetSelectedHexCoin()", start)
    text = text[:start] + """function VirtualReader:ApplyHexSelection()
  if self.coopGuest and tonumber(Players_NumLocalPlayers()) ~= 2 then
    return
  end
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
  local slots = {}
  local first = ""
  local foundSelected = false
  for slot = 1, MAX_HEX_COINS do
    local name = self:GetPartnerHexCoin(slot) == 0 and self.selectedHex[slot] or ""
    slots[slot] = name
    if name ~= "" then
      if first == "" then
        first = name
      end
      foundSelected = foundSelected or name == self.curSelectedHexCoin
    end
  end
  if not foundSelected then
    self.curSelectedHexCoin = first
  end
  self:CallFlashFunction("_root.SetHexCoins", table.concat(slots, ",") .. ",", coinAdded or false)
end

""" + text[end:]
    text = replace_once(text, """      local coinIndex = self:AddCoin(option, self.selectedHex, MAX_HEX_COINS)
      if coinIndex ~= -1 then
        if coinIndex == 1 then
          self.curSelectedHexCoin = self.selectedHex[1]
        end""", """      local coinIndex = self:AddHexCoin(option)
      if coinIndex ~= -1 then
        self.curSelectedHexCoin = option""")
    text = replace_once(text, """function VirtualReader:RemoveCoin(name)
  print("VirtualReader:RemoveCoin " .. name)""", """function VirtualReader:RemoveCoin(name)
  if name == nil or name == "" then
    return
  end""")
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
    text = replace_once(text, """    if self.selectedHex[i] == id and self.curSelectedHexCoin ~= id then
      self.curSelectedHexCoin = id""", """    if self.selectedHex[i] == id and self.curSelectedHexCoin ~= id and self:GetPartnerHexCoin(i) == 0 then
      self.curSelectedHexCoin = id
      if self.coopPartner ~= nil then
        return
      end""")
    text = replace_once(text, "function VirtualReader:AddCoin(name, coinTable, maxCoins)", """function VirtualReader:GetPartnerHexCoin(slot)
  if self.coopPartner == nil or tonumber(Players_NumLocalPlayers()) ~= 2 then
    return 0
  end
  return Players_GetHexCoin(slot - 1, self.coopPartner, true) or 0
end

function VirtualReader:CanAddCoopHex(name)
  if self.coopPartner == nil or tonumber(Players_NumLocalPlayers()) ~= 2 then
    return true
  end
  local coin = VirtualReaderData:GetHexCoinByName(name)
  if coin == nil or coin.type == "Bundle" then
    return true
  end
  local free = false
  for slot = 1, MAX_HEX_COINS do
    local id = self:GetPartnerHexCoin(slot)
    if id == coin.id then
      return false
    end
    free = free or (id == 0 and self.selectedHex[slot] == "")
  end
  return free
end

function VirtualReader:AddHexCoin(name)
  for slot = 1, MAX_HEX_COINS do
    if self.selectedHex[slot] == name then
      return -1
    end
  end
  for slot = 1, MAX_HEX_COINS do
    if self.selectedHex[slot] == "" and self:GetPartnerHexCoin(slot) == 0 then
      self.selectedHex[slot] = name
      return slot
    end
  end
  return -1
end

function VirtualReader:AddCoin(name, coinTable, maxCoins)""")
    return text


def show_partner_item_locks(text):
    text = replace_once(text, "function VirtualReader:CharacterLocked(character)\n", """function VirtualReader:CharacterLocked(character)
  if self:IsCharacterInUseByPartner(character) then
    return true
  end
""")
    text = replace_once(text, "function VirtualReader:IsCharacterSample(character)\n", """function VirtualReader:IsCharacterSample(character, ignorePartner)
  if not ignorePartner and self:IsCharacterInUseByPartner(character) then
    return false
  end
""")
    text = replace_once(text, "self:IsCharacterSample(VirtualReaderData.SourceAvatarData[i].Gateway) == true",
                        "self:IsCharacterSample(VirtualReaderData.SourceAvatarData[i].Gateway, true) == true")
    # Keep the existing availability and bundle rules for the hex catalog.
    if text.count("self:HexLocked(hexName)") != 2:
        raise ValueError("Unexpected hex catalog lock checks")
    text = text.replace("self:HexLocked(hexName)", "self:HexLocked(hexName, true)")
    text = replace_once(text, """function VirtualReader:HexLocked(hex)
  hexcoin = VirtualReaderData:GetHexCoinByName(hex)
  if hexcoin == nil then
    return false
  end""", """function VirtualReader:HexLocked(hex, ignorePartner)
  local hexcoin = VirtualReaderData:GetHexCoinByName(hex)
  if hexcoin == nil then
    return false
  end
  if not ignorePartner and self:IsDiscInUseByPartner(hexcoin, Players_GetHexCoin, MAX_HEX_COINS) then
    return true
  end""")
    text = replace_once(text, "function VirtualReader:GetCoinCount(coinName)\n", """function VirtualReader:IsDiscInUseByPartner(disc, getSlot, slotCount)
  if self.coopPartner == nil or tonumber(Players_NumLocalPlayers()) ~= 2
      or not disc or not disc.id or disc.id == 0 or disc.type == "Bundle" then
    return false
  end
  for slot = 0, slotCount - 1 do
    if getSlot(slot, self.coopPartner, true) == disc.id then
      return true
    end
  end
  return false
end

function VirtualReader:IsRoundDiscInUseByPartner(disc)
  -- The round slots include two power discs and one costume disc.
  return self:IsDiscInUseByPartner(disc, Players_GetRoundCoin, MAX_ROUND_COINS + 1)
end

function VirtualReader:GetCoinCount(coinName)
""")
    text = replace_once(text, "    return Players_GetRoundCoinsLeftById(coin.id)\n", """    if self:IsRoundDiscInUseByPartner(coin) then
      -- The ribbon uses a negative count for an occupied disc.
      return -1
    end
    return Players_GetRoundCoinsLeftById(coin.id)
""")
    text = replace_once(text, "    local coinCount = self:GetCoinCount(option)\n", """    local coinCount = self:GetCoinCount(option)
    if coinCount < 0 then
      Sfx_Play2D("GenericList_Cancel")
      return
    end
""")
    text = replace_once(text, """function VirtualReader:IsCostumeLocked(id)
  return VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())
end""", """function VirtualReader:IsCostumeLocked(id)
  return self:IsRoundDiscInUseByPartner(VirtualReaderData:GetRoundCoinByName(id))
      or VirtualReaderData:IsItemLocked(id, self:GetCollectionProfile())
end""")
    return replace_once(text, "function VirtualReader:CostumeLockedSelected(id)\n", """function VirtualReader:CostumeLockedSelected(id)
  if self:IsRoundDiscInUseByPartner(VirtualReaderData:GetRoundCoinByName(id)) then
    Sfx_Play2D("GenericList_Cancel")
    return
  end
""")


def patch_archive(path, *, guest_costumes=False, guest_discs=False):
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The input is not the verified 2.0 presentation archive")
    changes = {}
    with ZipFile(path) as archive:
        for filename, patch in (
            ("containerdata.lua", center_avatar_overlays),
            ("pausemenu.lua", lambda source: hide_guest_feats(only_one_collection(source))),
            ("virtualreader.lua", lambda source: hide_guest_game_tabs(use_shared_profile(source))),
            ("revive.lua", share_revive_characters),
            ("toolselect.lua", lambda source: equip_tools_for_screen_player(source, guest_discs)),
            ("toolselectgrid.lua", route_tool_grid_selection),
            ("cachedscreendata.lua", lambda source: set_cached_input_mode(source, guest_discs)),
            ("basemenu.lua", add_screen_cursor_requests),
            ("igp_popup.lua", use_screen_cursor_requests),
            ("challengeinfo.lua", lambda source: use_screen_cursor_requests(route_challenge_input_by_player(source))),
            ("challengeadvertisement.lua", enable_local_multiplayer_challenges),
            ("challengelobby.lua", use_screen_cursor_requests),
            ("challengeresults.lua", use_screen_cursor_requests),
            ("dialogtextbox.lua", use_screen_cursor_requests),
            ("multichoice.lua", use_screen_cursor_requests),
            ("missionpresentation.lua", use_screen_cursor_requests),
            ("ingametoyboxselectmenu.lua", use_screen_cursor_requests),
            ("logiccategories.lua", use_screen_cursor_requests),
            ("logicoptions.lua", use_screen_cursor_requests),
            ("dod_trapsourcegrid.lua", use_screen_cursor_requests),
            ("hitchingpostgrid.lua", use_screen_cursor_requests),
            ("vendorgrid.lua", use_screen_cursor_requests),
            ("skilltreegrid.lua", use_screen_cursor_requests),
            ("helpbubble.lua", use_screen_cursor_requests),
            ("leaderboard.lua", release_leaderboard_cursor),
            ("hud_controller_prompts_avatar.lua", hide_guest_mouse_prompt),
        ):
            source = archive.read(filename).decode("utf-8").replace("\r\n", "\n")
            changed = patch(source)
            if filename == "revive.lua":
                changed = use_screen_cursor_requests(changed)
                if guest_discs:
                    changed = pause_during_revive(changed)
            if filename == "virtualreader.lua" and (guest_costumes or guest_discs):
                changed = separate_guest_costume(changed)
                if guest_discs:
                    changed = separate_guest_discs(changed)
                    changed = choose_guest_character(changed)
                    changed = show_partner_item_locks(changed)
                    changed = poll_collection_bumpers(changed)
            changes[filename] = changed.replace("\n", "\r\n").encode("utf-8")
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, changes)


def patch_gateway_warning(path):
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() != GATEWAY_DATA_SHA256:
        raise ValueError("The input is not the verified 2.0 gateway data archive")

    filename = "gatewayerrors.lua"
    with ZipFile(BytesIO(stock)) as archive:
        source = archive.read(filename).decode("utf-8").replace("\r\n", "\n")
    start = source.index("\tDialogType_MissingAvatarDropout =")
    end = source.index("\tDialogType_MissingPlayset =", start)
    warning = source[start:end]
    warning = replace_once(warning, "IGP_MissingAvatarDropout_Desc", "IGP_MissingAvatar_Desc")
    for field in ("Properties", "PropertyIDs"):
        warning = replace_once(warning, f'{field} = "DROPOUT"', f'{field} = "VirtualReader,DROPOUT"')
    changed = (source[:start] + warning + source[end:]).replace("\n", "\r\n").encode("utf-8")
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, {filename: changed})


def patch_reader_movie(path, *, native_bumpers=False):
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
    patch_round_disc_lock(result)
    if native_bumpers:
        result[0x444E6:0x444E8] = bytes.fromhex("fa 0b")  # KeyMap.KEY_Z
        result[0x444FA:0x444FC] = bytes.fromhex("f6 0b")  # KeyMap.KEY_V
        page_events = b"KEY_Z,KEY_V"
    else:
        result[0x444E6:0x444E8] = bytes.fromhex("c7 0a")  # KeyMap.DEFAULT_LB
        result[0x444FA:0x444FC] = bytes.fromhex("c8 0a")  # KeyMap.DEFAULT_RB
        page_events = b"DEFAULT_LB,DEFAULT_RB"
    patch_hex_slot_labels(result)
    result[return_void:return_void] = extra
    result[body_length] += len(extra)
    result[locals_count] = 2
    result[method:method + 5] = signature

    # Append the Lua callback names without changing existing string indices.
    result[0xD3AC:0xD3AE] = bytes.fromhex("a8 1f")  # 4008 strings
    callbacks = (b"GetCostumeButtonLabel", b"GetHexSlotLockLabel")
    result[0x22FDB:0x22FDB] = b"".join(bytes([len(name)]) + name for name in callbacks)
    # Keyboard-only tab events let Lua own the physical bumper presses
    # without processing the same press twice.
    pc_keys = b"GN_LST_SELECT,GN_LST_CANCEL,CANCEL,RIGHT,LEFT,LEFT_NOREP,DEFAULT_Y,GN_LST_PAGE_UP,GN_LST_PAGE_DOWN"
    plala_keys = b"GN_LST_SELECT,GN_LST_CANCEL,CANCEL,UP,DOWN,RIGHT,LEFT,LEFT_NOREP,UP_NOREP,DEFAULT_X,DEFAULT_Y,GN_LST_PAGE_UP,GN_LST_PAGE_DOWN"
    for keys, extra_keys in ((pc_keys, b",DEFAULT_X,KEY_X"), (plala_keys, b"")):
        subscribed = keys.replace(b"GN_LST_PAGE_UP,GN_LST_PAGE_DOWN", page_events) + extra_keys
        key_offset = result.index(keys)
        if result[key_offset - 1] != len(keys):
            raise ValueError("Unexpected Win32 Virtual Reader input list")
        result[key_offset - 1:key_offset + len(keys)] = bytes([len(subscribed)]) + subscribed
    added = len(result) - len(movie)
    pack_into("<I", result, 4, len(result))
    pack_into("<I", result, docabc_length, unpack_from("<I", movie, docabc_length)[0] + added)
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, {"virtualreader.gfx": bytes(result)})


def patch_hex_slot_labels(movie):
    # SetCoinTabs has populated the tab with SetCoin. For a reserved hex
    # position, replace the empty-slot label with the stock occupied label.
    code = bytes.fromhex(
        "d2 12 29 00 00 "         # if (!isHex) goto done
        "62 06 66 b8 04 20 "
        "13 1f 00 00 "           # if (tab.nameText == null) goto done
        "5d d0 03 2c a7 1f "
        "62 05 46 d0 03 02 "     # label = CallLua("GetHexSlotLockLabel", slotIndex)
        "2a 12 0d 00 00 "        # if (!label) goto drop
        "62 06 66 b8 04 2b "
        "61 80 07 "              # tab.nameText.text = label
        "10 01 00 00 "           # goto done
        "29"                     # drop: pop the unused label
    )
    for address, delta in ((0x42488, len(code)), (0x424C2, -len(code))):
        relative = int.from_bytes(movie[address:address + 3], "little", signed=True)
        movie[address:address + 3] = (relative + delta).to_bytes(3, "little", signed=True)
    length = 374 + len(code)
    movie[0x423CC:0x423CE] = bytes([0x80 | (length & 0x7F), length >> 7])
    movie[0x424B0:0x424B0] = code


def patch_round_disc_lock(movie):
    # BaseVirtualReaderRibbonButton.SetState's round-disc branch. Reuse
    # its "locked" frame for a negative count, keeping 0 as NoRoundCoins.
    start, end = 0x4066D, 0x40690
    code = bytes.fromhex(
        "d0 "           # this
        "62 08 24 00 "  # coinCount, 0
        "15 0d 00 00 "  # if (coinCount < 0) goto locked
        "62 08 "         # coinCount
        "11 0e 00 00 "  # if (coinCount) goto normal
        "2c 9a 1c "     # "NoRoundCoins"
        "10 08 00 00 "  # goto apply state
        "2c 93 1c "     # locked: "locked"
        "10 01 00 00 "  # goto apply state
        "d1 "           # normal: requested state
        "4e 8e 04 01"   # apply state: super.SetState(state)
    )
    if len(code) > end - start:
        raise ValueError("The round-disc state handler exceeds its movie slot")
    movie[start:end] = code.ljust(end - start, b"\x02")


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

    # toggleCostumeHint.text = CallLua("GetCostumeButtonLabel")
    hint = bytes.fromhex("d0 66 c0 07 5d d0 03 2c a6 1f 46 d0 03 01 61 80 07")
    movie[0x41194:0x411C7] = hint.ljust(0x411C7 - 0x41194, b"\x02")


def patch_reader_controls(path, *, native_bumpers=False):
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() not in (CONTROLS_SHA256, CONTROLS_WITH_COSTUME_KEY_SHA256):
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
    next_id = max(row[1] for row in sheet.rows[2:]) + 1
    for key in ("X", "Z", "V") if native_bumpers else ("X",):
        event = f"UI_KEY_{key}"
        if event not in rows:
            binding = rows["UI_KEY_LEFT"].copy()
            binding[1] = next_id
            binding[name] = binding[action] = event
            binding[input_one] = rows[f"{key}_Key_Win32"][1]
            sheet.rows.append(binding)
            next_id += 1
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
                        help="bind the Virtual Reader's keyboard shortcuts")
    parser.add_argument("--gateway-data", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="update player 2's native missing-character warning")
    arguments = parser.parse_args()
    patched = patch_archive(arguments.stock, guest_costumes=arguments.guest_costumes, guest_discs=arguments.guest_discs)
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    with arguments.output.open("xb") as output:
        output.write(patched)
    print(hashlib.sha256(patched).hexdigest(), arguments.output)
    if arguments.gateway_data:
        stock, warning_output = arguments.gateway_data
        warning = patch_gateway_warning(stock)
        warning_output.parent.mkdir(parents=True, exist_ok=True)
        with warning_output.open("xb") as output:
            output.write(warning)
        print(hashlib.sha256(warning).hexdigest(), warning_output)
    if arguments.reader_movie:
        stock, movie_output = arguments.reader_movie
        movie = patch_reader_movie(stock, native_bumpers=arguments.guest_discs)
        movie_output.parent.mkdir(parents=True, exist_ok=True)
        with movie_output.open("xb") as output:
            output.write(movie)
        print(hashlib.sha256(movie).hexdigest(), movie_output)
    if arguments.reader_controls:
        stock, controls_output = arguments.reader_controls
        controls = patch_reader_controls(stock, native_bumpers=arguments.guest_discs)
        controls_output.parent.mkdir(parents=True, exist_ok=True)
        with controls_output.open("xb") as output:
            output.write(controls)
        print(hashlib.sha256(controls).hexdigest(), controls_output)


if __name__ == "__main__":
    main()
