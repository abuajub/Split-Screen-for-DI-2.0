local ava = require("AvaHelpers")
local ClassFactory = require("ClassFactory")
local MenuBase = require("MenuBase")
SettingsLanguage = ClassFactory.CreateClass("SettingsLanguage", MenuBase)

local messages = {
  EnglishNTSC = {
    confirm = "Quit the game now? The new language will be used the next time you launch the game.",
    failed = "Could not save the selected language. Please try again."
  },
  FrenchPAL = {
    confirm = "Quitter le jeu maintenant ? La langue sélectionnée sera utilisée au prochain lancement.",
    failed = "Impossible d’enregistrer la langue sélectionnée. Réessayez."
  },
  German = {
    confirm = "Das Spiel jetzt beenden? Die gewählte Sprache wird beim nächsten Start verwendet.",
    failed = "Die gewählte Sprache konnte nicht gespeichert werden. Bitte versuche es erneut."
  },
  SpanishNTSC = {
    confirm = "¿Salir del juego ahora? Se usará el idioma elegido la próxima vez que inicies el juego.",
    failed = "No se pudo guardar el idioma elegido. Inténtalo de nuevo."
  },
  BrazilianPortuguese = {
    confirm = "Sair do jogo agora? O idioma selecionado será usado na próxima vez que você iniciar o jogo.",
    failed = "Não foi possível salvar o idioma selecionado. Tente novamente."
  },
  Russian = {
    confirm = "Выйти из игры сейчас? Выбранный язык будет применён при следующем запуске.",
    failed = "Не удалось сохранить выбранный язык. Попробуйте ещё раз."
  }
}

function SettingsLanguage:onEnter(screenObj)
  self.listData = {}
  self.numVisibleElements = 6
  self.startId = 1
  self.currentLanguageId = nil
  local currentName = UI_GetCurrentLanguage()
  local labels = ava.splitToTable(LanguageSelect_GetList(), ",")
  for index = 0, UI_GetNumSupportedLanguages() - 1 do
    local name, languageId = UI_GetSupportedLanguage(index)
    local label = labels[index + 1] or name
    if name == currentName then
      self.currentLanguageId = languageId
      self.startId = index + 1
      label = ">" .. label .. "<"
    end
    self:AddListButton(languageId)
    self.listData[index + 1].text = label
  end
  self.messages = messages[self.currentLanguageId] or messages.EnglishNTSC
  SettingsLanguage.superClass().onEnter(self, screenObj)
end

function SettingsLanguage:SelectItem(option)
  local choice = self.listData[tonumber(option)]
  if not choice or choice.id == self.currentLanguageId then
    return
  end

  local popup = self:AddScreen({screenName = "Popup"})
  self:CallScreen(popup, "SetUsingTable", {
    title = "@Scn_ChangeLanguage",
    body = self.messages.confirm,
    list = "ButtonNo,ButtonYes",
    buttonPrompts = "Btn_Legend_Select",
    onSelect = function(id)
      if id == "ButtonYes" then
        if UI_ApplyLanguageChange(choice.id) then
          self:RequestExit()
          UI_QuitGame()
        else
          self:ScheduleTimer("ONE_SHOT", 0.1, "ShowLanguageSaveError")
        end
      end
    end,
    hideArrow = true
  }, true)
end

function SettingsLanguage:ShowLanguageSaveError()
  local popup = self:AddScreen({screenName = "Popup"})
  self:CallScreen(popup, "SetUsingTable", {
    title = "@Scn_ChangeLanguage",
    body = self.messages.failed,
    list = "SharedText_Ok",
    buttonPrompts = "Btn_Legend_Select",
    hideArrow = true
  }, true)
end
