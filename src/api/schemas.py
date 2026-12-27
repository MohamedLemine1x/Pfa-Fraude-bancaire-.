from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from src.api.authz import STATUTS_CLOS, STATUTS_OUVERTS

# Reponses possibles du client ; la chaine vide retire une reponse donnee.
REPONSES_CLIENT = ("contestee", "reconnue", "")


class TransactionInput(BaseModel):
    step: int
    type: str
    amount: float
    nameOrig: str
    nameDest: str
    oldbalanceOrg: float = 0.0
    newbalanceOrig: float = 0.0
    oldbalanceDest: float = 0.0
    newbalanceDest: float = 0.0
    # Signal faible retenu par le modele (`is_flagged_fraud`). Absent de la
    # requete, il valait zero sans que personne ne l'ait decide : le defaut est
    # desormais explicite et le client peut le renseigner.
    isFlaggedFraud: int = 0


class PredictRequest(BaseModel):
    transactions: List[TransactionInput]


class ScoredTransaction(BaseModel):
    step: int
    type: str
    amount: float
    nameOrig: str
    nameDest: str
    ml_score: float
    risk_level: str


class PredictResponse(BaseModel):
    count: int
    scored_transactions: List[ScoredTransaction]


class AlertResponse(BaseModel):
    alert_id: str
    tx_id: Optional[str] = None
    risk_level: str
    amount: float
    nameOrig: str
    nameDest: str
    ml_score: float
    type: str
    step: int
    timestamp: str
    status: str
    analyst: Optional[str] = None
    # Identifiant de compte du titulaire. `analyst` reste le nom affiche ; c'est
    # celui-ci qui fait autorite pour savoir qui porte le dossier.
    analyst_username: str = ""
    comment: str = ""
    client_response: str = ""
    # Quel modele a classe ce dossier. Vide pour les alertes anterieures a la
    # tracabilite : on ne peut pas le reconstituer apres coup, et l'inventer
    # serait pire que l'avouer.
    model_version: str = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AlertUpdate(BaseModel):
    status: Optional[str] = None
    analyst: Optional[str] = None
    comment: Optional[str] = None
    # Reponse du client sur une alerte le concernant (section 12.6).
    client_response: Optional[str] = None

    # Sans ces controles, n'importe quelle chaine etait enregistree : un statut
    # inconnu faisait ensuite tomber le formulaire de la page Alertes, qui
    # cherche le statut dans la liste des quatre statuts connus.
    @field_validator("status")
    @classmethod
    def _statut_connu(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in STATUTS_OUVERTS + STATUTS_CLOS:
            raise ValueError(f"statut inconnu : {v!r}")
        return v

    @field_validator("client_response")
    @classmethod
    def _reponse_connue(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in REPONSES_CLIENT:
            raise ValueError(f"reponse du client inconnue : {v!r}")
        return v


class ResetDemandeRequest(BaseModel):
    """Demande d'un code de reinitialisation."""

    username: str = Field(..., min_length=1, max_length=64)


class ResetConfirmeRequest(BaseModel):
    """Code recu et nouveau mot de passe choisi."""

    username: str = Field(..., min_length=1, max_length=64)
    # Six chiffres, mais la longueur n'est pas contrainte ici : un code mal
    # saisi doit compter comme un essai rate, pas comme une requete malformee,
    # sans quoi le plafond d'essais serait contournable.
    code: str = Field(..., min_length=1, max_length=16)
    new_password: str = Field(..., min_length=1, max_length=128)


class ResetResponse(BaseModel):
    """Reponse volontairement identique quel que soit le compte vise."""

    message: str


class NotificationReadRequest(BaseModel):
    """Accuses de lecture a enregistrer ou a retirer.

    Le proprietaire n'y figure pas : il est deduit du jeton. Sans cela, un
    appelant pourrait marquer lues les notifications d'un autre compte.
    """
    # notif_key -> alert_id ; l'alerte est conservee pour pouvoir purger les
    # accuses dont l'alerte a disparu.
    lues: Dict[str, str] = {}
    non_lues: List[str] = []


class NotificationReadResponse(BaseModel):
    lues: List[str]


def enregistrements(df) -> List[dict]:
    """Lignes d'un DataFrame pretes pour les schemas : valeurs manquantes en None.

    Depuis pandas 3, un champ NULL lu en base devient NaN dans un DataFrame
    (type chaine par defaut). Pydantic refuse NaN pour un Optional[str] :
    une alerte sans analyste assigne faisait echouer /alerts en 500 pour le
    client, dont les alertes passent par un DataFrame.
    """
    return [{k: (None if v != v else v) for k, v in ligne.items()}
            for ligne in df.to_dict("records")]


class AlertListResponse(BaseModel):
    total: int
    alerts: List[AlertResponse]


class ModelInfo(BaseModel):
    model: Optional[str] = None
    auc_pr: Optional[float] = None
    auc_roc: Optional[float] = None
    f1: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    threshold: Optional[float] = None
    model_path: Optional[str] = None
    type: Optional[str] = None
    # Identite de l'artefact servi, calculee sur son contenu. Permet de relier
    # un dossier a la version du modele qui l'a classe.
    model_version: Optional[str] = None


class StatsResponse(BaseModel):
    total_transactions: int
    fraud_count: int
    fraud_rate: float
    alerts_total: int
    alerts_by_status: Dict[str, int]
    alerts_by_risk: Dict[str, int]
