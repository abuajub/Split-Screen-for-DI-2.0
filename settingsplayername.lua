local playerNameText = {
  ["English (U.S.)"] = {
    language = 1,
    title = "Player Name",
    invalid = "Use up to 24 characters. Commas and formatting symbols are unavailable.",
    failed = "Could not save the player name. Please try again."
  },
  ["French (France)"] = {
    language = 2,
    title = "Nom du joueur",
    invalid = "Utilisez jusqu’à 24 caractères, sans virgules ni symboles de mise en forme.",
    failed = "Impossible d’enregistrer le nom du joueur. Réessayez."
  },
  German = {
    language = 3,
    title = "Spielername",
    invalid = "Verwende bis zu 24 Zeichen ohne Kommas oder Formatierungszeichen.",
    failed = "Der Spielername konnte nicht gespeichert werden. Bitte versuche es erneut."
  },
  ["Spanish (Latin America)"] = {
    language = 4,
    title = "Nombre del jugador",
    invalid = "Usa hasta 24 caracteres, sin comas ni símbolos de formato.",
    failed = "No se pudo guardar el nombre del jugador. Inténtalo de nuevo."
  },
  ["Portuguese (Brazil)"] = {
    language = 5,
    title = "Nome do jogador",
    invalid = "Use até 24 caracteres, sem vírgulas nem símbolos de formatação.",
    failed = "Não foi possível salvar o nome do jogador. Tente novamente."
  },
  Russian = {
    language = 6,
    title = "Имя игрока",
    invalid = "Введите до 24 символов без запятых и знаков разметки.",
    failed = "Не удалось сохранить имя игрока. Попробуйте ещё раз."
  }
}

local playerNameOptions = {"SplitScreen_PlayerName", "SplitScreen_GuestName"}

function SettingsMenu:onEnter(screenObj)
  SettingsMenu.superClass().onEnter(self, screenObj)
  if self.playerNameItems then
    self.numVisibleElements = math.max(self.numVisibleElements, #self.listData)
  end
end

function SettingsMenu:AddPlayerNameOptions()
  if platform ~= "TARGET_WIN32" or build ~= "TOYBOX_TOGO" or not SplitScreen_PlayerName then
    return
  end
  self.playerNameText = playerNameText[UI_GetCurrentLanguage()] or playerNameText["English (U.S.)"]
  self.playerNameItems = {}
  for player, option in ipairs(playerNameOptions) do
    self:AddListButton(option)
    local item = self.listData[#self.listData]
    item.playerNameSlot = player
    self.playerNameItems[player] = item
    self:RefreshPlayerNameOption(player)
  end
end

function SettingsMenu:RefreshPlayerNameOption(player)
  local name = SplitScreen_PlayerName(0, player)
  local label = self.playerNameText.title .. " " .. player
  if name and name ~= "" then
    label = label .. " (" .. name .. ")"
  end
  self.playerNameItems[player].text = label
end

function SettingsMenu:EditPlayerName(player)
  local result = SplitScreen_PlayerName(self.playerNameText.language, player)
  if result == 1 then
    self:RefreshPlayerNameOption(player)
    self:CallFlashFunction("_root.Rebuild")
  elseif result ~= 0 then
    local popup = self:AddScreen({screenName = "Popup"})
    self:CallScreen(popup, "SetUsingTable", {
      title = self.playerNameText.title .. " " .. player,
      body = result == -2 and self.playerNameText.invalid or self.playerNameText.failed,
      list = "SharedText_Ok",
      buttonPrompts = "Btn_Legend_Select",
      hideArrow = true
    }, true)
  end
end
