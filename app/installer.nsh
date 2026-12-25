; Ajouts à l'installateur d'electron-builder (nsis.include). Encodage : UTF-8 avec marque, exigé par NSIS.
; La désinstallation retire l'analyse de chaque nuit (iretro/planification.py, NOM_TACHE) : la tâche lancerait
; sinon un Python qui n'existe plus. Une mise à jour passe aussi par ici (--updated) et la garde.
; L'accès à distance (iretro/remote_pc/boot.py, TASK_NAME), s'il est en place, tourne sans fenêtre ni session avec le
; Python de l'appli : arrêté avant que ses fichiers soient remplacés, relancé après. Sans la tâche, rien ne se passe.
!macro customInit
  nsExec::Exec 'schtasks /End /TN "iRacingRetro\Allumage distant"'
  Pop $0
  ${if} $0 == 0
    Sleep 2000
  ${endIf}
!macroend

!macro customInstall
  nsExec::Exec 'schtasks /Run /TN "iRacingRetro\Allumage distant"'
  Pop $0
!macroend

!macro customUnInstall
  ${ifNot} ${isUpdated}
    nsExec::Exec 'schtasks /Delete /TN "iRacingRetro\Lot du soir" /F'
    Pop $0
    nsExec::Exec 'schtasks /End /TN "iRacingRetro\Allumage distant"'
    Pop $0
    nsExec::Exec 'schtasks /Delete /TN "iRacingRetro\Allumage distant" /F'
    Pop $0
  ${endIf}
!macroend
