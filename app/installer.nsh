; Ajouts à l'installateur d'electron-builder (nsis.include). Encodage : UTF-8 avec marque, exigé par NSIS.
; La désinstallation retire l'analyse de chaque nuit (iretro/planification.py, NOM_TACHE) : la tâche lancerait
; sinon un Python qui n'existe plus. Une mise à jour passe aussi par ici (--updated) et la garde.
!macro customUnInstall
  ${ifNot} ${isUpdated}
    nsExec::Exec 'schtasks /Delete /TN "iRacingRetro\Lot du soir" /F'
    Pop $0
  ${endIf}
!macroend
