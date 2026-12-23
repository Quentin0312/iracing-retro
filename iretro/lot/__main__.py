"""`python -m iretro.lot` (options : voir `iretro.lot`)."""
import sys

if __name__ == "__main__":
    # Un déplacement du dossier des données coupé en route (PC éteint) est fini ou annulé d'abord :
    # `common.DATA_DIR`, lu à l'import ci-dessous, désignerait sinon un dossier vide ou incomplet.
    from ..data_move import recover
    recover()
    from .main import main
    sys.exit(main())
