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


def enable_language_settings(text):
    return replace_once(text,
        'if platform == "TARGET_WIN32" and build == "TOYBOX_TOGO" and not UI_IsSteamGame() and not UI_IsPlalaGame() then\n'
        '    self:AddListButton("Scn_SelectLanguage")',
        'if platform == "TARGET_WIN32" and build == "TOYBOX_TOGO" and not UI_IsPlalaGame() then\n'
        '    self:AddListButton("Scn_SelectLanguage")',
    )


def enable_player_name_settings(text):
    text = replace_once(text,
        'if self.SelectedItem.id == "Scn_Online_Options" then',
        'if self.SelectedItem.playerNameSlot then\n'
        '      self:EditPlayerName(self.SelectedItem.playerNameSlot)\n'
        '    elseif self.SelectedItem.id == "Scn_Online_Options" then',
    )
    text = replace_once(text,
        '\nend\n\nfunction SettingsMenu:GetAttachCallbacksToStage()',
        '\n  self:AddPlayerNameOptions()\nend\n\nfunction SettingsMenu:GetAttachCallbacksToStage()',
    )
    name_menu = Path(__file__).with_name("settingsplayername.lua").read_text(encoding="utf-8")
    return text.rstrip() + "\n\n" + name_menu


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
  addOverlayPositions(ContainerData.children.UpSell)
  addOverlayPositions(ContainerData.children.UpsellSparks)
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


def use_host_progress_menus(text):
    text = replace_once(text, '''  elseif self.closeOption == "Scn_Pause_Options" then
    self:AddScreen({
      screenName = "InGameSettingsMenu"
    })''', '''  elseif self.closeOption == "Scn_Pause_Options" then
    self:AddScreen({
      screenName = "InGameSettingsMenu",
      playerNum = self.InstanceData.playerNum
    })''')
    text = replace_once(text, 'function PauseMenu:BuildList()\n', '''function PauseMenu:AddListButton(id, ...)
  if platform == "TARGET_WIN32"
      and (id == "Scn_ChallengeLog" or id == "SharedText_Save" or id == "SharedText_Load")
      and tonumber(Players_NumLocalPlayers()) == 2
      and tonumber(Players_NumPlayers()) == 2
      and not Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
    return
  end
  return MenuBase.AddListButton(self, id, ...)
end

function PauseMenu:BuildList()
''')
    text = replace_once(text, 'function PauseMenu:IsHost()\n', '''function PauseMenu:IsPrimaryLocalPause()
  if platform == "TARGET_WIN32"
      and tonumber(Players_NumPlayers()) == tonumber(Players_NumLocalPlayers()) then
    return Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum)
  end
end

function PauseMenu:GetQuitOption(viewportID)
  local isPrimary = self:IsPrimaryLocalPause()
  if isPrimary == nil then
    isPrimary = viewportID == 0
  end
  return isPrimary and "SharedText_Quit" or "Pause_Drop_Out"
end

function PauseMenu:IsHost()
  local isPrimary = self:IsPrimaryLocalPause()
  if isPrimary ~= nil then
    return isPrimary
  end
''')
    stock_quit = 'local quitOption = viewportID == 0 and "SharedText_Quit" or "Pause_Drop_Out"'
    if text.count(stock_quit) != 5:
        raise ValueError("Unexpected pause-menu quit options")
    return text.replace(stock_quit, "local quitOption = self:GetQuitOption(viewportID)")


def keep_local_coop_feats_open(text):
    text = replace_once(text, '''function FeatList:SetData(t)
  self.DataTable = t''', '''function FeatList:SetData(t)
  self.DataTable = t or {}
  self.DataTable.FeatListData = self.DataTable.FeatListData or {}
  self.selectedId = tonumber(self.selectedId) or 1''')
    text = replace_once(text, '''  self:SetFeatsMenu()
  self:SetFeatDetailsTable()''', '''  self:SetFeatsMenu()
  self:SetFeatDetailsTable()
  if self.localCoop and self.featsDetailsPanelHandle then
    self:RebuildDetailsPanel()
  end''')
    text = replace_once(text, '''function FeatList:onEnter()
  FeatList.superClass().onEnter(self)''', '''local KeyMap = require("KeyMap")

function FeatList:onEnter()
  self.localCoop = platform == "TARGET_WIN32"
      and tonumber(Players_NumLocalPlayers()) == 2
      and tonumber(Players_NumPlayers()) == 2
  FeatList.superClass().onEnter(self)''')
    text = replace_once(text, '''  needsInput = true,
  doesLocTest = true,''', '''  needsInput = true,
  playerBasedInput = true,
  doesLocTest = true,''')
    text = replace_once(text, '''function FeatList:onKeyDown(key)
  if self.numViews == 0 then''', '''function FeatList:onKeyDown(key)
  if self.localCoop then
    FeatList.superClass().onKeyDown(self, key)
  elseif self.numViews == 0 then''')
    text = replace_once(text, '''    return self:AddScreen({
      screenName = "FeatDetailsPanel"
    })''', '''    local screen = {screenName = "FeatDetailsPanel"}
    if self.localCoop then
      screen.playerNum = self.InstanceData.playerNum
      screen.exclusive = false
    end
    return self:AddScreen(screen)''')
    text = replace_once(text, '''    self.featsDetailsPanelHandle = self:CreateDetailsPanel()
    self.panelShowing = true''', '''    local handle = self:CreateDetailsPanel()
    if handle and handle ~= UI.INVALID_UI_HANDLE then
      self.featsDetailsPanelHandle = handle
      self.panelShowing = true
    end''')
    text = replace_once(text, '''  elseif not shouldShow and self.featsDetailsPanelHandle ~= nil then
    self:CallScreenFunction(self.featsDetailsPanelHandle, "CloseScreen")
    self.panelShowing = false''', '''  elseif not shouldShow and self.featsDetailsPanelHandle ~= nil then
    if self.localCoop then
      self:GoBack()
    else
      self:CallScreenFunction(self.featsDetailsPanelHandle, "CloseScreen")
      self.panelShowing = false
    end''')
    text = replace_once(text, '''  if self.numViews > 0 then
    self.featDetailsTable.showButtonLegend = true
  end''', '''  if not self.featsDetailsPanelHandle or not self.featDetailsTable then
    return
  end
  if self.numViews > 0 then
    self.featDetailsTable.showButtonLegend = true
  end''')
    text = replace_once(text, '''function FeatList:SelectItem(option)
  if platform == "TARGET_IOS"''', '''function FeatList:SelectItem(option)
  if self.localCoop then
    local index = tonumber(option)
    local item = self.listData[index]
    if item and not self:IsExitRequested() and not self:IsClosingDetails() then
      self.selectedId = index
      self:SetFeatDetailsTable()
      self:RebuildDetailsPanel()
      self.DataTable.closeOption = item.id
    end
    return
  end
  if platform == "TARGET_IOS"''')
    text = replace_once(text, '''function FeatList:SelectedItemChanged(id)
  self.selectedId = tonumber(id)''', '''function FeatList:SelectedItemChanged(id)
  local index = tonumber(id)
  if not self.listData[index] then
    return
  end
  self.selectedId = index''')
    text = replace_once(text, '''      local t = {}
      t.text = "@" .. key''', '''      local t = {id = key}
      t.text = "@" .. key''')
    text = replace_once(text, '''  local selectedItemName = ava.GetTableKeyByIndex(self.DataTable.FeatListData, self.selectedId)
  self.featDetailsTable = self.DataTable.FeatListData[selectedItemName]''', '''  local item = self.listData[self.selectedId]
  self.featDetailsTable = item and self.DataTable.FeatListData[item.id]''')
    return replace_once(text, '''function FeatList:CloseScreen()
  self:CloseFeatDetailsScreen()
  self:RequestExit()
end''', '''function FeatList:IsClosingDetails()
  if self.closingDetailsHandle and UI.GetScreenFromScreenHandle(self.closingDetailsHandle) then
    return true
  end
  self.closingDetailsHandle = nil
  return false
end

function FeatList:GoBack()
  if not self.localCoop then
    FeatList.superClass().GoBack(self)
    return
  end
  if self.backPending or self:IsExitRequested() or self:IsClosingDetails() then
    return
  end
  self.backPending = true
  self:ScheduleTimer("OS_ONE_SHOT", 0.05, "FinishCoopBack")
end

function FeatList:FinishCoopBack()
  self.backPending = false
  if self:IsExitRequested() then
    return
  end
  local handle = self.featsDetailsPanelHandle
  if handle then
    self.featsDetailsPanelHandle = nil
    self.panelShowing = false
    local details = UI.GetScreenFromScreenHandle(handle)
    if details then
      self.closingDetailsHandle = handle
      details:RequestExit()
    end
    return
  end
  self:RequestExit()
end

function FeatList:CloseScreen()
  if self.localCoop then
    self:GoBack()
  else
    self:CloseFeatDetailsScreen()
    self:RequestExit()
  end
end

function FeatList:onExit()
  if self.localCoop then
    local details = self.featsDetailsPanelHandle and UI.GetScreenFromScreenHandle(self.featsDetailsPanelHandle)
    if details and not details:IsExitRequested() then
      details:RequestExit()
    end
    self.featsDetailsPanelHandle = nil
    local agentHandle = Players.GetAvatarFromPlayerId(self.InstanceData.playerNum)
    SendMessageToHelpManager("MissionLogClosed", "", agentHandle)
  end
  FeatList.superClass().onExit(self)
end''')


def keep_save_load_on_host(text):
    return replace_once(text, '''  local localPlayers = ava.splitToTable(localPlayerStr, ",")
  for i, v in ipairs(localPlayers) do
    local playerId = tonumber(v)
    if playerId ~= hostID then
      self.pausedLocalPlayer = playerId''', '''  local localCoop = platform == "TARGET_WIN32"
      and not System_InFrontEndOld()
      and tonumber(Players_NumPlayers()) == 2
      and tonumber(Players_NumLocalPlayers()) == 2
  local localPlayers = ava.splitToTable(localPlayerStr, ",")
  for _, v in ipairs(localPlayers) do
    local playerId = tonumber(v)
    if playerId and ((localCoop and not Players_IsPlayerFirstLocalPlayer(playerId)
        and playerId ~= self.InstanceData.playerNum) or (not localCoop and playerId ~= hostID)) then
      self.pausedLocalPlayer = playerId''')


def release_failed_load(text):
    text = replace_once(text, '''  local t = self.listData[indx]
  local res, msg
  local slotlevel = self.slotlevel or t.slotlevel''', '''  local t = self.pendingLoadItem or self.listData[indx]
  self.pendingLoadItem = nil
  if not t then
    self:HandleLoadLevelResult(0)
    return
  end
  local res, msg
  local slotlevel = self.slotlevel or t.slotlevel''')
    text = replace_once(text, '''  if not isToybox and UGC_CloudSaveByDefault() then
    self.LoadLevelResultTimer''', '''  if res == 1 and not isToybox and UGC_CloudSaveByDefault() then
    self.LoadLevelResultTimer''')
    text = replace_once(text, '''  done, res = SaveLoad_GetLoadResult()''', '''  local done, res, msg = SaveLoad_GetLoadResult()''')
    return replace_once(text, '''function GameSaveLoadUGCBase:HandleLoadLevelResult(res, msg)
  if res ~= 1 then
    self.UGCBase_Loading = false
    self.MessagePopup.title = "Scn_ErrorPopup_Title"
    self.MessagePopup.body = msg''', '''function GameSaveLoadUGCBase:HandleLoadLevelResult(res, msg)
  if res ~= 1 then
    self.UGCBase_Loading = false
    self.MessagePopup.title = "Scn_ErrorPopup_Title"
    self.MessagePopup.body = msg or ""''')


def recover_load_screen(text):
    text = replace_once(text, '''function GameLoad:DoSelectItem(option)''', '''function GameLoad:HandleLoadLevelResult(res, msg)
  if res ~= 1 then
    self.GameLoad_Loading = false
  end
  GameLoad.superClass().HandleLoadLevelResult(self, res, msg)
end

function GameLoad:DoSelectItem(option)''')
    text = replace_once(text, '''  local res = 0
  if curPlayset == "ToyBox" then''', '''  if not t then
    self.GameLoad_Loading = false
    return
  end
  self.pendingLoadItem = t
  local res = 0
  if curPlayset == "ToyBox" then''')
    text = replace_once(text, '''  local t = self.listData[selectedIndx]
  if t.isStoredGlobally''', '''  local t = self.listData[selectedIndx]
  if not t then
    return
  end
  if t.isStoredGlobally''')
    return replace_once(text, '''function GameLoad:onKeyDown(key)
  if UI_IsPlalaGame()''', '''function GameLoad:onKeyDown(key)
  if self.GameLoad_Loading or self:LoadInProgress() then
    return
  end
  if UI_IsPlalaGame()''')


def handle_save_result(text):
    text = replace_once(text, '''function GameSave:SaveFinished(t)
  if self.doSaveCloud then''', '''function GameSave:SaveFinished(t)
  if t.error then
    self.isSavingLocal = false
    self:SetFocus(true)
    self.MessagePopup.body = t.msg and #t.msg > 0 and t.msg or "Scn_ErrorToyBoxGameSave"
    self:ShowPopupMessage()
    GameSave.superClass().SaveFinished(self, t)
    return
  end
  if self.doSaveCloud then''')
    text = replace_once(text, '''  if t.error and t.msg and #t.msg > 0 then
    self.MessagePopup.body = t.msg
    self:ShowPopupMessage()
    GameSave.superClass().SaveFinished(self, t)
    return
  end
''', '')
    return replace_once(text, '''    pauseScreen:RequestExit()
    self:GoBack()''', '''    if pauseScreen then
      pauseScreen:RequestExit()
    end
    self:GoBack()''')


def choose_guest_character(text):
    text = replace_once(text, '  VirtualReader.superClass().onEnter(self)\n', '''  self.coopJoining = self.coopGuest and VirtualReader_GetCurrentAvatarSku(player, -1) == 1
  self.pendingJoinCharacter = nil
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
    local character = self.pendingJoinCharacter
    self.pendingJoinCharacter = nil
    if character then
      local avatar = self:GetAvailableAvatarData(character)
      if not avatar or self:IsCharacterInUseByPartner(character)
          or (self:CharacterLocked(character) and not self:IsCharacterSample(character))
          or not self:IsIGPValid(character)
          or VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, avatar.sku_id) ~= 1 then
        Sfx_Play2D("GenericList_Cancel")
      end
    end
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
            if not self:GetAvailableAvatarData(option) or not self:IsIGPValid(option) then
              Sfx_Play2D("GenericList_Cancel")
              return
            end
            self.pendingJoinCharacter = option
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


def use_revive_world_pause(text):
    guard = '  if platform ~= "TARGET_WIN32" or self.ownsRevivePause then'
    host_guard = '''  if platform ~= "TARGET_WIN32" or self.ownsRevivePause
      or (self.coopPartner ~= nil and not self.coopGuest) then'''
    text = replace_once(text, guard, host_guard)
    return replace_once(text, 'self:ScheduleTimer("ONE_SHOT", delayTime, "ShowQuitButton")',
                        'self:ScheduleTimer("OS_ONE_SHOT", delayTime, "ShowQuitButton")')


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
    text = replace_once(text, "  Revive.superClass().onExit(self)\n", """  Revive.superClass().onExit(self)
  self:ReleaseRevivePause()
""")
    return use_revive_world_pause(text)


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


def use_wall_clock_for_collection_input(text):
    return replace_once(text, 'self:ScheduleTimer("REPEAT", 1 / 60, "PollCollectionBumpers")',
                        'self:ScheduleTimer("OS_REPEAT", 1 / 60, "PollCollectionBumpers")')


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
    text = replace_once(text, "function VirtualReader:onExit()\n", """function VirtualReader:onExit()
  if self.collectionBumperTimer ~= nil then
    self:RemoveTimer(self.collectionBumperTimer)
    self.collectionBumperTimer = nil
  end
""")
    return use_wall_clock_for_collection_input(text)


def use_collection_shortcuts(text):
    text = replace_once(text, '''function VirtualReader:PollCollectionBumpers()
''', '''function VirtualReader:PollCollectionNavigation()
  local buttons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -11)
  local previous = self.collectionNavigation or buttons
  self.collectionNavigation = buttons
  if self.collectionHasFocus == false or self.switching or self.isPurchaseSparkRibbonOpen
      or not (self:IsHexMode() or self:IsRoundMode()) or UI_IsPlalaGame() then
    return
  end
  if buttons % 2 == 1 and previous % 2 == 0 then
    self:CallFlashFunction("_root.MoveCursorDown")
  elseif buttons >= 2 and previous < 2 then
    self:CallFlashFunction("_root.MoveCursorUp")
  end
end

function VirtualReader:PollCollectionBumpers()
  self:PollCollectionNavigation()
''')
    start = text.index("function VirtualReader:GetNextCoinIndex(currentIx)\n")
    end = text.index("function VirtualReader:ApplyHexSelection()\n", start)
    text = text[:start] + """function VirtualReader:GetInstalledDisc(slot)
  if self:IsHexMode() and slot >= 1 and slot <= MAX_HEX_COINS then
    if self:GetPartnerHexCoin(slot) == 0 then
      return self.selectedHex[slot]
    end
  elseif self:IsRoundMode() and slot >= 1 and slot <= MAX_ROUND_COINS then
    return self.selectedRound[slot]
  end
end

function VirtualReader:GetNextCoinIndex(currentIx)
  local count = self:IsHexMode() and MAX_HEX_COINS or MAX_ROUND_COINS
  for i = currentIx + 1, count do
    local disc = self:GetInstalledDisc(i)
    if disc and disc ~= "" then
      return i
    end
  end
  return currentIx
end

function VirtualReader:GetPreviousCoinIndex(currentIx)
  if currentIx == 0 then
    currentIx = (self:IsHexMode() and MAX_HEX_COINS or MAX_ROUND_COINS) + 1
  end
  for i = currentIx - 1, 1, -1 do
    local disc = self:GetInstalledDisc(i)
    if disc and disc ~= "" then
      return i
    end
  end
  return 0
end

function VirtualReader:RemoveFocusedDisc(slot)
  if self.switching or self.isPurchaseSparkRibbonOpen then
    return false
  end
  local disc = self:GetInstalledDisc(tonumber(slot) or 0)
  if not disc or disc == "" then
    return false
  end
  self:RemoveCoin(disc)
  return true
end

""" + text[end:]
    text = replace_once(text, '''    if self.selectedRound[i] ~= nil then
      self.curSelectedRoundCoin = self.selectedRound[1]
    end''', '''    local remaining = self:GetNextCoinIndex(0)
    if remaining ~= 0 then
      self.curSelectedRoundCoin = self.selectedRound[remaining]
    end''')
    text = replace_once(text, '''function VirtualReader:ShowFilter()
  local filterHandle''', '''function VirtualReader:ShowFilter()
  if platform == "TARGET_WIN32" and (UI_IsPlalaGame() or self:GetCurrentFilter() == ""
      or self.isPurchaseSparkRibbonOpen) then
    return
  end
  local filterHandle''')
    text = replace_once(text, '''      screenName = "VirtualReaderFilterChooser"
''', '''      screenName = "VirtualReaderFilterChooser",
      playerNum = self.InstanceData.playerNum
''')
    return remap_collection_buttons(use_collection_triggers(text))


def use_collection_triggers(text):
    start = text.index("function VirtualReader:PollCollectionBumpers()\n  self:PollCollectionNavigation()")
    end = text.index("function VirtualReader:TabChangedHelper(difference)", start)
    text = text[:start] + """function VirtualReader:PollCollectionBumpers()
  self:PollCollectionNavigation()
  local buttons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -12)
  local previous = self.collectionTabButtons
  self.collectionTabButtons = buttons
  if self.collectionHasFocus == false then
    return
  end
  if buttons % 2 == 1 and previous % 2 == 0 then
    self:ShowFilter()
    return
  end
  if buttons >= 8 and previous < 8 then
    self:LevelUp()
    return
  end
  local pressedLeft = buttons % 4 >= 2 and previous % 4 < 2
  local pressedRight = buttons % 8 >= 4 and previous % 8 < 4
  if pressedLeft ~= pressedRight then
    self:TabChangedHelper(pressedLeft and -1 or 1)
  end
end

""" + text[end:]
    if '    self.collectionTabButtons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -12)' in text:
        return text
    return replace_once(text, '''    local buttons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -3)
    self.collectionLeftHeld = buttons % 2 == 1
    self.collectionRightHeld = buttons >= 2''', '''    self.collectionTabButtons = VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -12)''')


def remap_collection_buttons(text):
    text = replace_once(text, '''function VirtualReader:LevelUp(id)
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then''', '''function VirtualReader:LevelUp(id)
  if platform == "TARGET_WIN32" then
    if not self:IsCharacterMode() or self.collectionHasFocus == false
        or self.isPurchaseSparkRibbonOpen or self.switching then
      return
    end
    local character = self.currentPickedChar
    if not self:GetAvailableAvatarData(character) or self:CharacterLocked(character) then
      return
    end
    -- The engine reports -1 before the first progression record exists.
    -- The price already checks whether another level is available.
    if VirtualReaderData:GetLevelUpSparkCost(character) <= 0
        or UI.GetHandleFromName("UpSell", self.InstanceData.playerNum) ~= UI.INVALID_UI_HANDLE then
      return
    end
  end
  if platform == "TARGET_IOS" or platform == "TARGET_ANDROID" then''')
    return replace_once(text, '''    local upsellHandle = self:AddScreen({screenName = "UpSell"})
    print("self.currentPickedChar " .. self.currentPickedChar)''', '''    local upsellHandle = self:AddScreen({
      screenName = "UpSell",
      playerNum = self.InstanceData.playerNum
    })
    if not upsellHandle or upsellHandle == UI.INVALID_UI_HANDLE then
      return
    end
    print("self.currentPickedChar " .. self.currentPickedChar)''')


def refresh_collection_after_level_purchase(text):
    return replace_once(text, '''    local handle = UI.GetHandleFromName("VirtualReader", 0)
    if handle ~= UI.INVALID_UI_HANDLE then
      self:CallScreenFunctionByScreenName("VirtualReader", 0, "RebuildBuildMenuOptions")
    end
  elseif self:IsUpSellItemRespec() then''', '''    local player = self.InstanceData.playerNum
    local handle = UI.GetHandleFromName("VirtualReader", player)
    if handle ~= UI.INVALID_UI_HANDLE then
      self:CallScreenFunction(handle, "RebuildBuildMenuOptions")
    end
  elseif self:IsUpSellItemRespec() then''')


def open_collection_level_purchase(text):
    return replace_once(text, '''  if (platform == "TARGET_WIN32" or platform == "TARGET_WIN8") and self:IsUpSellItemHex() == false and self:IsUpSellItemBundle() == false and self:IsUpSellItemRespec() == false and self:IsUpSellItemCostume() == false and self:IsUpSellItemRound() == false and (self:IsUpSellItemAvatar() == false or self:IsUpSellItemInPlayset() == true or self:IsUpSellItemInBasicStarterPack() == true) then''', '''  local useStarterPack = (platform == "TARGET_WIN32" or platform == "TARGET_WIN8")
      and not (platform == "TARGET_WIN32" and self.isLevelUp and not UI_IsPlalaGame())
  if useStarterPack and self:IsUpSellItemHex() == false and self:IsUpSellItemBundle() == false
      and self:IsUpSellItemRespec() == false and self:IsUpSellItemCostume() == false
      and self:IsUpSellItemRound() == false and (self:IsUpSellItemAvatar() == false
          or self:IsUpSellItemInPlayset() == true or self:IsUpSellItemInBasicStarterPack() == true) then''')


def filter_coop_prompts(text, screen):
    if screen == "hud_controller_prompts_avatar":
        text = replace_once(text, '    self:UpdateActionPrompt("Scn_ToggleMouse:67")', '''    if tonumber(Players_NumLocalPlayers()) ~= 2 or Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
      self:UpdateActionPrompt("Scn_ToggleMouse:67")
    end''')
    return replace_once(text, "  local icon = self:MapAction(prompt)\n", '''  local player = self.InstanceData.playerNum
  if platform == "TARGET_WIN32" and player and player >= 0 then
    if (prompt == "Scn_ToggleMouse" or string.match(prompt, "^Scn_Shoot"))
        and VirtualReader_GetCurrentAvatarSku(player, -7) == 1 then
      return
    end
    if prompt == "Scn_Pickup" and VirtualReader_GetCurrentAvatarSku(player, -8) > 0 then
      return
    end
  end
  local icon = self:MapAction(prompt)
''')


def route_challenge_input_by_player(text):
    text = replace_once(text, '''  priority = 0,
  needsInput = true
}
ChallengeInfo.iconFileDir''', '''  priority = 0,
  needsInput = true,
  playerBasedInput = true
}
ChallengeInfo.iconFileDir''')
    text = enable_local_multiplayer_challenges(text)
    text = replace_once(text, "function ChallengeInfo:SetList()\n", '''function ChallengeInfo:IsLocalDungeonTravel()
  local name = self.DataTable.Name
  if (name ~= "@LevelChangeRequest" and name ~= "LevelChangeRequest")
      or tonumber(Players_NumLocalPlayers()) ~= 2 or tonumber(Players_NumPlayers()) ~= 2 then
    return false
  end
  local playset = UI_GetZoneMgrString("<current>", "UIPlaysetFilter")
  if playset == "Kyln" or playset == "Brave" then
    return true
  end
  local zone = UI_GetPlayerZoneName(self.InstanceData.playerNum) or ""
  local dungeon = zone:lower():match("^tbx_dungeon_(%a+)_")
  return dungeon == "kyln" or dungeon == "brv"
end

function ChallengeInfo:AcceptInvitation()
  if self.submittingInvite or self:IsExitRequested() then
    return
  end
  self.submittingInvite = true
  if not self:IsLocalDungeonTravel()
      or Activity_AcceptInvite(self.InstanceData.playerNum, self.DataTable.InviteID, 1) ~= 1 then
    self.closeOption = "acceptInvite"
  end
  self:RequestExit()
end

function ChallengeInfo:SetList()
''')
    text = replace_once(text, "function ChallengeInfo:onEnter()\n", '''function ChallengeInfo:CheckDungeonInvite()
  local player = self.InstanceData.playerNum
  if VirtualReader_GetCurrentAvatarSku(player, -8) ~= self.DataTable.InviteID + 1
      and not self:IsExitRequested() and not self.submittingInvite then
    self:RequestExit()
  end
end

function ChallengeInfo:WatchDungeonInvite()
  local player = self.InstanceData.playerNum
  if not self.dungeonInviteTimer and self.DataTable and not self.DataTable.IsHost and self:IsLocalDungeonTravel()
      and VirtualReader_GetCurrentAvatarSku(player, -8) == self.DataTable.InviteID + 1 then
    self.dungeonInviteTimer = self:ScheduleTimer("OS_REPEAT", 0.2, "CheckDungeonInvite")
  end
end

function ChallengeInfo:onEnter()
''')
    text = replace_once(text, "  self.isOnline = IsOnline(self.InstanceData.playerNum)\n", '''  self.isOnline = IsOnline(self.InstanceData.playerNum)
  self:WatchDungeonInvite()
''')
    text = replace_once(text, "  self:Init()\n  self:SetList()\n", '''  self:Init()
  self:SetList()
  self:WatchDungeonInvite()
''')
    text = replace_once(text, "function ChallengeInfo:onExit()\n", '''function ChallengeInfo:onExit()
  if self.dungeonInviteTimer then
    self:RemoveTimer(self.dungeonInviteTimer)
    self.dungeonInviteTimer = nil
  end
''')
    text = replace_once(text, '''  elseif UI_GetIsChallengeMissionBehavior() then
    self:AddDataEntry({
      id = "acceptInvite",''', '''  elseif self:IsLocalDungeonTravel() or UI_GetIsChallengeMissionBehavior() then
    self:AddDataEntry({
      id = "acceptInvite",''')
    text = replace_once(text, '''  elseif key == KeyMap.GN_LST_SELECT and not self.DataTable.IsHost then
    self.closeOption = "acceptInvite"
    Activity_AcceptInvite(self.InstanceData.playerNum, self.DataTable.InviteID)
    self:RequestExit()
''', '''  elseif key == KeyMap.GN_LST_SELECT and not self.DataTable.IsHost then
    self:AcceptInvitation()
''')
    text = replace_once(text, '''    else
      self.closeOption = "acceptInvite"
      self:RequestExit()
    end
  end
end

function ChallengeInfo:ChangeCategory''', '''    else
      self:AcceptInvitation()
    end
  end
end

function ChallengeInfo:ChangeCategory''')
    text = replace_once(text, '''    if self.listData[i].text == option then
      self.closeOption = self.listData[i].id
''', '''    if self.listData[i].text == option then
      if self.listData[i].id == "acceptInvite" then
        self:AcceptInvitation()
        return
      end
      self.closeOption = self.listData[i].id
''')
    text = replace_once(text, "function ChallengeInfo:GoBack()\n", """function ChallengeInfo:GoBack()
  if self.submittingInvite then
    return
  end
""")
    return replace_once(text, '''  elseif self.closeOption == "acceptInvite" then
    Activity_AcceptInvite(self.InstanceData.playerNum, self.DataTable.InviteID)
    Activity_StartActivityInvite(self.InstanceData.playerNum, self.DataTable.Description, self.DataTable.Name, self.DataTable.RouteType, self.DataTable.IsHost)
''', '''  elseif self.closeOption == "acceptInvite" then
    self.closeOption = nil
    local player = self.InstanceData.playerNum
    Activity_AcceptInvite(player, self.DataTable.InviteID)
    Activity_StartActivityInvite(player, self.DataTable.Description, self.DataTable.Name, self.DataTable.RouteType, self.DataTable.IsHost)
''')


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


def skip_editor_release_for_skill_purchase(text):
    # Confirming a skill does not use the Toy Box editor's virtual controller.
    text = replace_once(text, '''    body = "@Scn_PurchaseGridItem",
    list = "ButtonYes,ButtonNo",
''', '''    body = "@Scn_PurchaseGridItem",
    list = "ButtonYes,ButtonNo",
    skipToyBoxButtonRelease = platform == "TARGET_WIN32",
''')
    return use_screen_cursor_requests(text)


def honor_popup_editor_release_option(text):
    text = replace_once(text, "  self.onSelect = t.onSelect\n",
                        "  self.onSelect = t.onSelect\n  self.skipToyBoxButtonRelease = t.skipToyBoxButtonRelease\n")
    return replace_once(text, '''  if build == "TOYBOX_TOGO" and self.buttonPrompts ~= nil and string.find(self.buttonPrompts, "Select") then
    ToyboxController_ButtonUp("QUEUE_CB_X")
''', '''  if build == "TOYBOX_TOGO" and not self.skipToyBoxButtonRelease
      and self.buttonPrompts ~= nil and string.find(self.buttonPrompts, "Select") then
    ToyboxController_ButtonUp("QUEUE_CB_X")
''')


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


def show_rejected_guest_portrait(text):
    return replace_once(text,
        "      local avatarIcon = UI_GetAvatarNameForIGPPopup(self.InstanceData.playerNum)\n", """      local player = self.InstanceData.playerNum
      local rejectedSku = VirtualReader_GetCurrentAvatarSku(player, -9)
      local rejectedAvatar = rejectedSku > 0 and require("VirtualReaderData"):GetAvatarBySku(rejectedSku)
      local avatarIcon = rejectedAvatar and rejectedAvatar.Gateway or UI_GetAvatarNameForIGPPopup(player)
""")


def show_guest_minigame_figure_warning(text):
    text = replace_once(text, '''function IGP_Popup:SetUsingTable(t)
  IGP_Popup.superClass().SetUsingTable(self, t)
  self.DataTable = t
end

function IGP_Popup:RefreshData(t)
  IGP_Popup.superClass().SetUsingTable(self, t)
  self.DataTable = t
  self:RefreshBody(t)
end
''', '''local function GetGuestMinigameFigureText(t, player)
  -- The unmodified gateway archive offers only Drop Out on these dialogs.
  local isFigureDropout = t.ids == "DROPOUT" and (t.iconType == "Player"
    or t.title == "IGP_MissingAvatar_Title" or t.title == "@IGP_MissingAvatar_Title")
  if t.ids ~= "VirtualReader,DROPOUT" and not isFigureDropout then
    return
  end

  local playset = UI_GetZoneMgrString("<current>", "UIPlaysetFilter")
  if playset ~= "Brave" and playset ~= "Stitch" and playset ~= "Kyln" and playset ~= "Asgard" then
    return
  end
  local sku = UI_GetZoneMgrInt("<current>", "sku")
  local skuTitle
  if sku == 2 then
    skuTitle = "Scn_Concept_MarvelToyBox"
  elseif sku == 3 then
    skuTitle = "GAME_TITLE_DISNEY_SKU"
  else
    return
  end

  local name = Translator_TranslateString(skuTitle, true, player)
  local title = Translator_TranslateString("IGP_MarvelOnly_Title", true, player)
  local body = Translator_TranslateString("IGP_MarvelOnly_Desc", true, player)
  return "#*#" .. title:gsub("<SKU>", name), "#*#" .. body:gsub("<SKU>", name)
end

function IGP_Popup:SetUsingTable(t)
  IGP_Popup.superClass().SetUsingTable(self, t)
  self.DataTable = t
  self.minigameFigureTitle, self.minigameFigureBody = GetGuestMinigameFigureText(t, self.InstanceData.playerNum)
end

function IGP_Popup:RefreshData(t)
  self:SetUsingTable(t)
  if self.minigameFigureTitle then
    self:CallFlashFunction("_root.RefreshTitle", self.minigameFigureTitle)
    self:CallFlashFunction("_root.RefreshBody", self.minigameFigureBody)
  else
    self:RefreshBody(t)
  end
end
''')
    text = replace_once(text, 'function IGP_Popup:GetHeaderData(id, field)\n', '''function IGP_Popup:GetHeaderData(id, field)
  if self.minigameFigureTitle then
    if field == "title" then
      return self.minigameFigureTitle
    elseif field == "icon" then
      return IGP_Popup.iconFileDir .. "icon_warning"
    end
  end
''')
    return replace_once(text, '''  if field == "text" then
    local body = "BODY"
''', '''  if field == "text" then
    if self.minigameFigureBody then
      return self.minigameFigureBody
    end
    local body = "BODY"
''')


def layout_shared_editor(text):
    layout = """function CointainerBase:ApplySharedEditorLayout(handle, name)
  local position = self:getPositionData(self:getScreenData(name or "RibbonToyBox"), "single", 0)
  self:CallFlashFunction("_root.ClearArgData")
  self:CallFlashFunction("_root.AddArgDataKeyValue", "numberOfPlayers", 1)
  self:CallFlashFunction("_root.AddArgDataKeyValue", "orientation", self.orientation)
  self:CallFlashFunction("_root.AddArgDataKeyValue", "viewport", 0)
  self:CallFlashFunction("_root.SetPosition", handle, position[1], position[2])
  self:CallFlashFunction("_root.HandleViewportChange", handle)
end
"""
    layout_start = "\nfunction CointainerBase:ApplySharedEditorLayout("
    next_function = "\nfunction CointainerBase:GetChildPositionFromHandle"
    if layout_start in text:
        start = text.index(layout_start)
        end = text.index(next_function, start)
        text = text[:start] + "\n" + layout + text[end:]
    else:
        text = replace_once(text, next_function, "\n" + layout + next_function)

    refresh = "\nfunction CointainerBase:RefreshSharedEditorLayout()"
    if refresh in text:
        start = text.index(refresh)
        end = text.index("\nend\n", start) + len("\nend\n")
        text = text[:start] + text[end:]
        text = replace_once(text, 'local Allen = require("Allen")\nlocal ava = require("AvaHelpers")',
                            'local Allen = require("Allen")')
        text = text.replace("  self:RefreshSharedEditorLayout()\n", "")
    stock = '''    if handle ~= UI.INVALID_UI_HANDLE then
      self:CallFlashFunction("_root.AddArgDataKeyValue", "viewport", viewport)'''
    shared = '''    if handle ~= UI.INVALID_UI_HANDLE then
      if platform == "TARGET_WIN32" and playerNum >= 0
          and (luaName == "RibbonToyBox" or luaName == "hud_perf_meters")
          and VirtualReader_GetCurrentAvatarSku(playerNum, -10) == 1 then
        self:ApplySharedEditorLayout(handle, luaName)
        self:CallFlashFunction("_root.ClearArgData")
        self:CallFlashFunction("_root.AddArgDataKeyValue", "numberOfPlayers", self.numberOfPlayers)
        self:CallFlashFunction("_root.AddArgDataKeyValue", "orientation", self.orientation)
        return
      end
      self:CallFlashFunction("_root.AddArgDataKeyValue", "viewport", viewport)'''
    if shared not in text:
        text = replace_once(text, stock, shared)
    return text


def layout_shared_editor_meter(text):
    movie_loaded = "  self:InitMovieValues()\n  self:Show()\nend"
    shared_movie_loaded = """  self:InitMovieValues()
  local player = self.InstanceData.playerNum
  if platform == "TARGET_WIN32" and player >= 0 and VirtualReader_GetCurrentAvatarSku(player, -10) == 1 then
    local container = UI.GetDefaultContainerHandle()
    if container ~= UI.INVALID_UI_HANDLE then
      self:CallScreenFunction(container, "ApplySharedEditorLayout", self.InstanceData.handle, "hud_perf_meters")
    end
  end
  self:Show()
end"""
    if shared_movie_loaded in text:
        return text
    return replace_once(text, movie_loaded, shared_movie_loaded)


def keep_shared_editor_movie_callback(text):
    wrapper = '''local loadRibbonMovie = build == "TOYBOX_TOGO" and RibbonToyBox.MovieLoaded
    or RibbonToyBox.superClass().MovieLoaded

function RibbonToyBox:MovieLoaded(...)
  loadRibbonMovie(self, ...)
  self.sharedEditorMovieLoaded = true
  self.sharedEditorLayoutApplied = nil
  self:UpdateSharedEditorPresentation()
end

'''
    previous_wrapper = wrapper.replace("  self.sharedEditorLayoutApplied = nil\n", "")
    if previous_wrapper in text:
        return replace_once(text, previous_wrapper, wrapper)
    if wrapper in text:
        return text
    old_wrapper = '''function RibbonToyBox:MovieLoaded(...)
  RibbonToyBox.superClass().MovieLoaded(self, ...)
  self.sharedEditorMovieLoaded = true
  self:UpdateSharedEditorPresentation()
end

'''
    if old_wrapper in text:
        text = replace_once(text, old_wrapper, "")
    on_exit = "function RibbonToyBox:onExit()"
    return replace_once(text, on_exit, wrapper + on_exit)


def stop_editor_on_back(text):
    go_back = '''  Place_CancelEditorIdle(self.InstanceData.playerNum)
  RibbonToyBox.superClass().GoBack(self)'''
    close_on_back = '''  Place_CancelEditorIdle(self.InstanceData.playerNum)
  if platform == "TARGET_WIN32" then
    self.leavingEditor = true
    self.shouldReturnToSpark = false
    Place_SetShouldReturnToSpark(self.InstanceData.playerNum, false)
  end
  RibbonToyBox.superClass().GoBack(self)'''
    if close_on_back in text:
        return text
    text = replace_once(text, go_back, close_on_back)
    return replace_once(text, '''  RibbonToyBox.superClass().onExit(self)
  if self.shouldReturnToSpark then''', '''  RibbonToyBox.superClass().onExit(self)
  if self.leavingEditor then
    self.leavingEditor = nil
    if self.EditMode ~= self.EditMode_Normal then
      Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
    end
  end
  if self.shouldReturnToSpark then''')


def use_shared_editor_ui(text):
    text = stop_editor_on_back(keep_shared_editor_movie_callback(text))
    text = text.replace("VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -7)",
                        "VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -10)")
    text = text.replace("VirtualReader_GetCurrentAvatarSku(player, -7)",
                        "VirtualReader_GetCurrentAvatarSku(player, -10)")
    # Older patched archives only shut down the guest editor in Object mode.
    # Allow actual user exits to shut down Spark mode too, while the ribbon's
    # internal transition into object editing continues using the same editor.
    legacy_guest_exit = '''  elseif platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2
      and not Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum) then
    Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
'''
    if legacy_guest_exit in text:
        text = replace_once(text, legacy_guest_exit, "")
    stock_exit = '''function RibbonToyBox:Exit()
  self.quitByUser = true
  if self.doingSparkMode == true then
    if self.quitOnExit == true then
      Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
    end
  else
    Place_SetEditMode(self.InstanceData.playerNum, "RumpusEditorModeObject")
  end
  self:RequestExit()
end'''
    guest_exit = '''function RibbonToyBox:IsGuestLocalEditor()
  return platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2
      and not Players_IsPlayerFirstLocalPlayer(self.InstanceData.playerNum)
end

function RibbonToyBox:Exit(keepEditing)
  self.quitByUser = true
  if self:IsGuestLocalEditor() and not keepEditing then
    self.shouldReturnToSpark = false
    Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
  elseif self.doingSparkMode == true then
    if self.quitOnExit == true then
      Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
    end
  else
    Place_SetEditMode(self.InstanceData.playerNum, "RumpusEditorModeObject")
  end
  self:RequestExit()
end'''
    if guest_exit not in text:
        text = replace_once(text, stock_exit, guest_exit)
        text = replace_once(text, "        self.quitByUser = true\n        self:Exit()",
                            "        self.quitByUser = true\n        self:Exit(true)")
        text = replace_once(text, '''  Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
  self:RequestExit()
end

function RibbonToyBox:SelectedLockedItem''', '''  if self:IsGuestLocalEditor() then
    self.shouldReturnToSpark = false
  end
  Place_StopPlaceMode(self.InstanceData.playerNum, 0, false)
  self:RequestExit()
end

function RibbonToyBox:SelectedLockedItem''')
    if "function RibbonToyBox:UpdateSharedEditorPresentation()" in text:
        before = '''      self:CallScreenFunction(container, "ApplySharedEditorLayout", self.InstanceData.handle)
      self:SetupDisplayData()
    end'''
        focused = before.replace("      self:SetupDisplayData()", "      self:SetupDisplayData()\n      self:ForceFocus()")
        ready = focused.replace("      self:ForceFocus()", '''      if self:IsGuestLocalEditor() then
        self:SetNeedsInput(true)
      end
      self:ForceFocus()''')
        if ready in text:
            return text
        return replace_once(text, focused if focused in text else before, ready)
    update = '''function RibbonToyBox:PlaceUpdate()
  RibbonToyBox.superClass().PlaceUpdate(self)
end'''
    if "local partnerEditorHud = {" in text:
        start = text.index("local partnerEditorHud = {")
        end = text.index("\n\nfunction RibbonToyBox:PlaceSelectedItem()", start)
        text = text[:start] + update + text[end:]
        text = replace_once(text, '  print("RibbonToyBox: onExit\\n")\n  self:RestoreSharedEditorHud()\n',
                            '  print("RibbonToyBox: onExit\\n")\n')
    text = replace_once(text, '''  self:showTime("onEnter.End  ")
  Place_SetEditMode(self.InstanceData.playerNum, "RumpusEditorModeIdle")
  Place_SetShouldReturnToSpark(self.InstanceData.playerNum, false)''', '''  self:showTime("onEnter.End  ")
  Place_SetEditMode(self.InstanceData.playerNum, "RumpusEditorModeIdle")
  Place_SetShouldReturnToSpark(self.InstanceData.playerNum, false)
  if platform == "TARGET_WIN32" and tonumber(Players_NumLocalPlayers()) == 2 then
    self:UpdateSharedEditorPresentation()
    self.sharedEditorTimer = self:ScheduleTimer("OS_REPEAT", 0.1, "UpdateSharedEditorPresentation")
  end''')
    text = replace_once(text, '  print("RibbonToyBox: onExit\\n")\n', '''  print("RibbonToyBox: onExit\\n")
  if self.sharedEditorTimer ~= nil then
    self:RemoveTimer(self.sharedEditorTimer)
    self.sharedEditorTimer = nil
  end
  self.sharedEditorMovieLoaded = nil
  self:RestoreSharedEditorHud()
''')
    return replace_once(text, update, update + '''

local partnerEditorHud = {
  "Player_HUD_Combined", "Player2_HUD_Combined", "HUD_PowerDiskMeter", "hud_radar",
  "hud_controller_prompts", "hud_controller_prompts_avatar"
}

function RibbonToyBox:CollectDisplayData()
  RibbonToyBox.superClass().CollectDisplayData(self)
  if platform == "TARGET_WIN32" and VirtualReader_GetCurrentAvatarSku(self.InstanceData.playerNum, -10) == 1 then
    -- GetViewportCount uses a zero-based value for the movie.
    self.DisplayData.numViewports = 0
  end
end

function RibbonToyBox:HideSharedEditorHud(name, player)
  local handle = UI.GetHandleFromName(name, player)
  if handle ~= UI.INVALID_UI_HANDLE then
    local screen = UI.GetScreenFromScreenHandle(handle)
    if screen and screen:IsVisible() then
      self.sharedEditorHud[handle] = screen
      screen:Hide()
    end
  end
end

function RibbonToyBox:RestoreSharedEditorHud()
  if self.sharedEditorHud then
    for handle, screen in pairs(self.sharedEditorHud) do
      if UI.GetScreenFromScreenHandle(handle) == screen then
        screen:Show()
      end
    end
    self.sharedEditorHud = nil
  end
  self.sharedEditorLayoutApplied = nil
end

function RibbonToyBox:UpdateSharedEditorPresentation()
  local player = self.InstanceData.playerNum
  if platform ~= "TARGET_WIN32" or VirtualReader_GetCurrentAvatarSku(player, -10) ~= 1 then
    self:RestoreSharedEditorHud()
    return
  end
  if self.sharedEditorHud == nil then
    self.sharedEditorHud = {}
  end
  if self.sharedEditorMovieLoaded and not self.sharedEditorLayoutApplied then
    local container = UI.GetDefaultContainerHandle()
    if container ~= UI.INVALID_UI_HANDLE then
      self.sharedEditorLayoutApplied = true
      self:CallScreenFunction(container, "ApplySharedEditorLayout", self.InstanceData.handle)
      self:SetupDisplayData()
      if self:IsGuestLocalEditor() then
        self:SetNeedsInput(true)
      end
      self:ForceFocus()
    end
  end
  for _, id in ipairs(ava.splitToTable(Players_GetLocalPlayers(), ",")) do
    local partner = tonumber(id)
    if partner and partner ~= player then
      for _, name in ipairs(partnerEditorHud) do
        self:HideSharedEditorHud(name, partner)
      end
      self:HideSharedEditorHud("hud_Marker", partner)
    end
  end
  self:HideSharedEditorHud("hud_Marker", player)
  self:HideSharedEditorHud("hud_Marker", -1)
end''')


def patch_shared_editor_archive(path):
    stock = path.read_bytes()
    changes = {}
    patches = (
        ("containerbase.lua", layout_shared_editor),
        ("hud_perf_meters.lua", layout_shared_editor_meter),
        ("ribbontoybox.lua", use_shared_editor_ui),
    )
    with ZipFile(BytesIO(stock)) as archive:
        for filename, patch in patches:
            source = archive.read(filename).decode("utf-8").replace("\r\n", "\n")
            changes[filename] = patch(source).replace("\n", "\r\n").encode("utf-8")
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, changes)


def patch_archive(path, *, guest_costumes=False, guest_discs=False, language_settings=False,
                  player_name_settings=False, collection_shortcuts=False):
    if collection_shortcuts and not guest_discs:
        raise ValueError("The collection shortcuts require the shared disc selection")
    stock = path.read_bytes()
    if hashlib.sha256(stock).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The input is not the verified 2.0 presentation archive")
    changes = {}
    with ZipFile(path) as archive:
        for filename, patch in (
            ("containerdata.lua", center_avatar_overlays),
            ("pausemenu.lua", lambda source: use_host_progress_menus(only_one_collection(source))),
            ("featlist.lua", keep_local_coop_feats_open),
            ("gamesaveloadugcbase.lua", lambda source: release_failed_load(keep_save_load_on_host(source))),
            ("gameload.lua", recover_load_screen),
            ("gamesave.lua", handle_save_result),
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
            ("skilltreegrid.lua", skip_editor_release_for_skill_purchase),
            ("popup_base.lua", honor_popup_editor_release_option),
            ("helpbubble.lua", use_screen_cursor_requests),
            ("leaderboard.lua", release_leaderboard_cursor),
            ("hud_controller_prompts_avatar.lua", lambda source: filter_coop_prompts(source, "hud_controller_prompts_avatar")),
            ("hud_controller_prompts.lua", lambda source: filter_coop_prompts(source, "hud_controller_prompts")),
        ):
            source = archive.read(filename).decode("utf-8").replace("\r\n", "\n")
            changed = patch(source)
            if filename == "igp_popup.lua" and guest_discs:
                changed = show_rejected_guest_portrait(changed)
                changed = show_guest_minigame_figure_warning(changed)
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
                    if collection_shortcuts:
                        changed = use_collection_shortcuts(changed)
            changes[filename] = changed.replace("\n", "\r\n").encode("utf-8")
        if collection_shortcuts:
            upsell = archive.read("upsell.lua").decode("utf-8").replace("\r\n", "\n")
            upsell = open_collection_level_purchase(refresh_collection_after_level_purchase(upsell))
            changes["upsell.lua"] = upsell.replace("\n", "\r\n").encode("utf-8")
        if language_settings or player_name_settings:
            settings = archive.read("settingsmenu.lua").decode("utf-8").replace("\r\n", "\n")
            if language_settings:
                settings = enable_language_settings(settings)
            if player_name_settings:
                settings = enable_player_name_settings(settings)
            changes["settingsmenu.lua"] = settings.replace("\n", "\r\n").encode("utf-8")
        if language_settings:
            language_menu = Path(__file__).with_name("settingslanguage.lua").read_text(encoding="utf-8")
            changes["settingslanguage.lua"] = language_menu.replace("\n", "\r\n").encode("utf-8")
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
    for dialog, next_dialog in (
        ("MissingAvatarDropout", "MissingPlayset"),
        ("MismatchedToysP2", "MismatchedPlayset"),
    ):
        start = source.index(f"\tDialogType_{dialog} =")
        end = source.index(f"\tDialogType_{next_dialog} =", start)
        warning = source[start:end]
        if dialog == "MissingAvatarDropout":
            warning = replace_once(warning, "IGP_MissingAvatarDropout_Desc", "IGP_MissingAvatar_Desc")
        for field in ("Properties", "PropertyIDs"):
            warning = replace_once(warning, f'{field} = "DROPOUT"', f'{field} = "VirtualReader,DROPOUT"')
        source = source[:start] + warning + source[end:]
    changed = source.replace("\n", "\r\n").encode("utf-8")
    sys.path.insert(0, str(REFERENCE))
    from game_files import zip_replace_checked
    return zip_replace_checked(stock, {filename: changed})


def patch_reader_movie(path, *, native_bumpers=False, collection_shortcuts=False):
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
    if collection_shortcuts:
        patch_collection_shortcut_movie(result)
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
    added_strings = (b"GetCostumeButtonLabel", b"GetHexSlotLockLabel")
    if collection_shortcuts:
        added_strings += (b"RemoveFocusedDisc", b"@button_north", b"LT", b"RT")
    string_count = 4006 + len(added_strings)
    result[0xD3AC:0xD3AE] = bytes((0x80 | (string_count & 0x7F), string_count >> 7))
    result[0x22FDB:0x22FDB] = b"".join(bytes([len(s)]) + s for s in added_strings)
    # Keyboard-only tab events let Lua own the physical bumper presses
    # without processing the same press twice.
    pc_keys = b"GN_LST_SELECT,GN_LST_CANCEL,CANCEL,RIGHT,LEFT,LEFT_NOREP,DEFAULT_Y,GN_LST_PAGE_UP,GN_LST_PAGE_DOWN"
    plala_keys = b"GN_LST_SELECT,GN_LST_CANCEL,CANCEL,UP,DOWN,RIGHT,LEFT,LEFT_NOREP,UP_NOREP,DEFAULT_X,DEFAULT_Y,GN_LST_PAGE_UP,GN_LST_PAGE_DOWN"
    pc_extra = b",DEFAULT_X,KEY_X"
    for keys, extra_keys in ((pc_keys, pc_extra), (plala_keys, b"")):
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


def patch_collection_shortcut_movie(movie):
    # Work in the verified stock ABC before the other edits shift its offsets.
    # These are offsets within VirtualReader_win32.keyDownListener.
    listener = 0x4420A
    done = 0x33D

    def branch(opcode, origin, target):
        return bytes([opcode]) + pack("<i", target - origin - 4)[:3]

    def replace_in_listener(start, end, code):
        if len(code) > end - start:
            raise ValueError("The collection shortcut exceeds its movie slot")
        movie[listener + start:listener + end] = code.ljust(end - start, b"\x02")

    # Use literal button labels in the existing hint clips. Gold Edition
    # does not resolve the trigger localization keys in this movie.
    movie[0x4183C + 0x25:0x4183C + 0x27] = bytes.fromhex("aa 1f")  # LT
    movie[0x4183C + 0x38:0x4183C + 0x3A] = bytes.fromhex("ab 1f")  # RT
    for offset in (0x2D4, 0x305):
        address = 0x42A7A + offset
        movie[address:address + 3] = b"\x26\x02\x02"  # Allow the gamepad hint on Windows.
    movie[0x42A7A + 0x31A:0x42A7A + 0x31C] = bytes.fromhex("a9 1f")  # @button_north

    # Lua routes vertical input on PC. Preserve the disc selection when the
    # movie receives select or horizontal navigation while a slot has focus.
    for address in (0x422E3 + 0x28, 0x422E3 + 0x41,
                    0x422E3 + 0x98, 0x43673 + 0x191, 0x43673 + 0x206, 0x43673 + 0x286,
                    0x38DF1 + 0x187, 0x38DF1 + 0x1B3, 0x38DF1 + 0x250,
                    0x38DF1 + 0x2A3, 0x38DF1 + 0x31A, 0x39534 + 0x15):
        if movie[address:address + 3] != bytes.fromhex("60 cb 03"):
            raise ValueError(f"Unexpected collection navigation code at {address:#x}")
        movie[address:address + 3] = bytes.fromhex("26 02 02")  # true

    # Reset focus when entering any tab, including play sets and Toy Box Games.
    movie[0x43673 + 0x29:0x43673 + 0x39] = bytes.fromhex("d0 24 00 68 e2 07").ljust(16, b"\x02")

    # CoinTab.HideAll clears the glow as well as the hints when a disc is removed.
    hide_glow = bytes.fromhex("d0 66 b7 04 27 61 dd 0e")  # this.glowStub.visible = false
    movie[0x39324 + 0x72:0x39324 + 0x7F] = hide_glow.ljust(13, b"\x02")

    # CoinTab.SetGlowActive shows the existing X hint on PC. The A hint opens
    # disc details only on Plala, so keep its condition while enabling the glow.
    only_plala = bytes.fromhex("60 cb 03") + branch(0x12, 0x8B, 0xC0)
    is_hex = bytes.fromhex("5d d0 03 2c f8 19 46 d0 03 01")
    info_hint = only_plala + is_hex + branch(0x11, 0x88 + len(only_plala) + len(is_hex), 0xC0)
    movie[0x39534 + 0x88:0x39534 + 0xA7] = info_hint.ljust(0xA7 - 0x88, b"\x02")

    # MoveCursorDown used to skip navigation when the ribbon had focus.
    # Read the equipped slots even if the filtered ribbon is empty.
    move_cursor_down = 0x44602
    body = 0x08  # Keep getlocal_0 and pushscope in the AVM2 prologue.
    if movie[move_cursor_down + body - 2:move_cursor_down + body] != b"\xd0\x30":
        raise ValueError("Unexpected scope setup in MoveCursorDown")
    ribbon_item = movie[move_cursor_down + 0x1B:move_cursor_down + 0x29]
    select_previous = bytes.fromhex("d0 5d d0 03 2c c4 1d d0 66 e2 07 46 d0 03 02 68 e2 07")
    read_focus = bytes.fromhex("d0 66 e2 07")
    focus_disc = bytes.fromhex("5d d0 03 2c ea 1c 2c 01 4f d0 03 02")
    focus_ribbon = (movie[move_cursor_down + 0x64:move_cursor_down + 0x79]
                    + movie[move_cursor_down + 0x7C:move_cursor_down + 0x8A])
    focus_test = body + len(select_previous) + len(read_focus)
    test_ribbon_item = focus_test + 4 + len(focus_disc)
    mark_ribbon_item = test_ribbon_item + len(ribbon_item) + 1 + 4
    skip_ribbon = mark_ribbon_item + 5
    ribbon = skip_ribbon + 4
    show_ribbon = ribbon + len(ribbon_item) + 1 + 4
    redraw = show_ribbon + len(focus_ribbon)
    move_down = (
        select_previous + read_focus + branch(0x12, focus_test, ribbon) + focus_disc
        + ribbon_item + b"\x20" + branch(0x13, mark_ribbon_item - 4, redraw)
        + bytes.fromhex("d0 4f 9f 08 00") + branch(0x10, skip_ribbon, redraw)
        + ribbon_item + b"\x20" + branch(0x13, show_ribbon - 4, redraw) + focus_ribbon
        + bytes.fromhex("d0 4f a0 08 00 47")
    )
    if len(move_down) > 0x96 - body:
        raise ValueError("The Down shortcut exceeds its movie slot")
    movie[move_cursor_down + body:move_cursor_down + 0x96] = move_down.ljust(0x96 - body, b"\x02")

    # X reaches this fallback only when the character's costume was not toggled.
    # Keep Plala's legacy level-up action and route PC X to the focused slot.
    fallback, remove = 0xC2, 0x1CF
    plala = bytes.fromhex("60 cb 03")
    default_x = bytes.fromhex("d1 66 fa 0e 60 4b 66 c5 0a")
    old_branch = fallback + len(plala) + 4 + len(default_x)
    replace_in_listener(fallback, 0xEA, plala + branch(0x12, fallback + len(plala), remove)
                        + default_x + branch(0x19, old_branch, 0x180)
                        + branch(0x10, old_branch + 4, done))

    # The Lua predicate checks the exact focused slot and refuses empty or
    # partner-owned slots. Move the highlight only after a successful removal.
    remove_disc = bytes.fromhex("5d d0 03 2c a8 1f d0 66 e2 07 46 d0 03 02")
    move_down = bytes.fromhex("d0 4f 9e 08 00")
    after_remove = remove + len(remove_disc)
    replace_in_listener(remove, 0x271, remove_disc + branch(0x12, after_remove, done)
                        + move_down + branch(0x10, after_remove + 4 + len(move_down), done))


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


def add_gamepad_combo_input(sheets):
    sheet, = sheets
    columns = {title: index for index, title in enumerate(sheet.rows[1])}
    name, kind, input_one, input_two = (columns[key] for key in ("Name", "ControlType", "Input1", "Input2"))
    rows = {row[name]: row for row in sheet.rows[2:]}
    melee = rows["USE_PROP_filter_Win32"]
    mouse = rows["MOUSELEFT_Key_Win32"][1]
    gamepad = rows["Y_Button_Win32"][1]
    combo_name = "USE_PROP_inputs_Win32"
    existing = rows.get(combo_name)
    if existing is not None:
        if (melee[input_one], existing[kind], existing[input_one], existing[input_two]) != (
            existing[1], "Combo Any", mouse, gamepad
        ):
            raise ValueError("Unexpected combined melee binding")
        return False
    if melee[kind] != "Filter" or melee[input_one] != mouse:
        raise ValueError("Unexpected Win32 melee binding")

    # Feed the normal held state into the game's release and tap watchers.
    # Leave the original melee filter in place so it still applies its contexts.
    combo = rows["ATTACK_filter_Win32"].copy()
    combo[1] = max(row[1] for row in sheet.rows[2:]) + 1
    combo[name] = combo_name
    combo[kind] = "Combo Any"
    combo[columns["Contexts"]] = ""
    combo[input_one] = mouse
    combo[input_two] = gamepad
    sheet.rows.append(combo)
    melee[input_one] = combo[1]
    return True


def patch_editor_controls(path):
    sys.path[:0] = [str(REFERENCE), str(REFERENCE.parent / "recipes" / "control_tables")]
    import xldb
    from game_files import zip_replace_checked

    stock = path.read_bytes()
    filename = "user_interface_controls_win32.xldb"
    avatar_filename = "avatar_controls_win32.xldb"
    with ZipFile(BytesIO(stock)) as archive:
        sheets = xldb.parse(archive.read(filename))
        avatar_sheets = xldb.parse(archive.read(avatar_filename))
    changes = {}
    if add_gamepad_combo_input(avatar_sheets):
        changes[avatar_filename] = xldb.dumps(avatar_sheets)
    sheet, = sheets
    columns = {title: index for index, title in enumerate(sheet.rows[1])}
    name, input_one, input_two = (columns[key] for key in ("Name", "Input1", "Input2"))
    rows = {row[name]: row for row in sheet.rows[2:]}
    place = rows["UI_RBN_TB_PLACE_filter"]
    editor_ok = "UI_RBN_TB_OK_filter_Win32"
    if editor_ok in rows and place[input_one] == rows[editor_ok][1]:
        return zip_replace_checked(stock, changes) if changes else stock
    original_ok = rows["UI_OK_filter"]
    if place[input_one] != original_ok[1]:
        raise ValueError("Unexpected Toy Box placement input")

    # Keep the existing keyboard inputs and the tutorial restriction. Add
    # physical A to this editor command without changing other UI actions.
    next_id = max(row[1] for row in sheet.rows[2:]) + 1
    combo = rows["OK"].copy()
    combo[1] = next_id
    combo[name] = "RBN_TB_OK_Win32"
    combo[columns["ControlType"]] = "Combo Any"
    combo[input_one] = original_ok[input_one]
    combo[input_two] = rows["A_Button_Win32"][1]
    restricted = original_ok.copy()
    restricted[1] = next_id + 1
    restricted[name] = editor_ok
    restricted[input_one] = combo[1]
    place[input_one] = restricted[1]
    sheet.rows.extend((combo, restricted))
    changes[filename] = xldb.dumps(sheets)
    return zip_replace_checked(stock, changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--guest-costumes", action="store_true", help="share equipped costumes with the second player")
    parser.add_argument("--guest-discs", action="store_true", help="enable separate guest disc selections")
    parser.add_argument("--language-settings", action="store_true", help="show the language option in the Gold Edition main menu")
    parser.add_argument("--player-name-settings", action="store_true", help="show the player name option in the Gold Edition main menu")
    parser.add_argument("--collection-shortcuts", action="store_true",
                        help="enable LB for the filter, Y for level purchase and X for the focused disc")
    parser.add_argument("--shared-editor-ui", action="store_true", help="patch the shared editor in an existing presentation archive")
    parser.add_argument("--reader-movie", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="build the companion Virtual Reader movie archive")
    parser.add_argument("--reader-controls", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="bind the Virtual Reader's keyboard shortcuts")
    parser.add_argument("--editor-controls", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="bind controller placement in the editor and melee in the Win32 control table")
    parser.add_argument("--gateway-data", type=Path, nargs=2, metavar=("STOCK", "OUTPUT"),
                        help="update player 2's native character warnings")
    arguments = parser.parse_args()
    if arguments.collection_shortcuts and (arguments.shared_editor_ui or not arguments.guest_discs or not arguments.reader_movie):
        parser.error("--collection-shortcuts requires --guest-discs and --reader-movie on the stock archive pass")
    if arguments.shared_editor_ui:
        if arguments.language_settings:
            parser.error("--language-settings must be used when building from the stock archive")
        if arguments.player_name_settings:
            parser.error("--player-name-settings must be used when building from the stock archive")
        patched = patch_shared_editor_archive(arguments.stock)
    else:
        patched = patch_archive(
            arguments.stock, guest_costumes=arguments.guest_costumes, guest_discs=arguments.guest_discs,
            language_settings=arguments.language_settings,
            player_name_settings=arguments.player_name_settings,
            collection_shortcuts=arguments.collection_shortcuts,
        )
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
        movie = patch_reader_movie(stock, native_bumpers=arguments.guest_discs, collection_shortcuts=arguments.collection_shortcuts)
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
    if arguments.editor_controls:
        stock, controls_output = arguments.editor_controls
        controls = patch_editor_controls(stock)
        controls_output.parent.mkdir(parents=True, exist_ok=True)
        with controls_output.open("xb") as output:
            output.write(controls)
        print(hashlib.sha256(controls).hexdigest(), controls_output)


if __name__ == "__main__":
    main()
