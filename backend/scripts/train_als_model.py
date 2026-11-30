import os
import joblib
import numpy as np
from scipy import sparse
from implicit.als import AlternatingLeastSquares

from database.database import get_db
from database.models import UserGameLibrary

def train_als_model(output_path: str = "als_artifacts.joblib") -> bool:
    db = next(get_db())
    try:
        records = (
            db.query(
                UserGameLibrary.user_id,
                UserGameLibrary.appid,
                UserGameLibrary.playtime_forever,
            )
            .filter(UserGameLibrary.status == 2)
            .all()
        )
    finally:
        db.close()

    if not records:
        return False

    # Sortowanie gwarantuje deterministyczne indeksy niezależne od PYTHONHASHSEED
    user_ids = sorted({r.user_id for r in records})
    app_ids = sorted({r.appid for r in records})

    user_to_index = {uid: i for i, uid in enumerate(user_ids)}
    app_to_index = {aid: i for i, aid in enumerate(app_ids)}
    index_to_app = {i: aid for aid, i in app_to_index.items()}

    rows = [user_to_index[r.user_id] for r in records]
    cols = [app_to_index[r.appid] for r in records]

    # Przeliczenie playtime na wagę zaangażowania (confidence score)
    values = [1.0 + 2.0 * np.log1p(max(0, r.playtime_forever or 0)) for r in records]

    user_item_matrix = sparse.csr_matrix(
        (values, (rows, cols)),
        shape=(len(user_ids), len(app_ids)),
        dtype=np.float32,
    )

    model = AlternatingLeastSquares(
        factors=64,
        regularization=0.05,
        iterations=15,
        random_state=42,
    )
    model.fit(user_item_matrix)

    artifacts = {
        "model": model,
        "user_item_matrix": user_item_matrix,
        "user_to_index": user_to_index,
        "app_to_index": app_to_index,  # Przydatne do model.similar_items()
        "index_to_app": index_to_app,
    }
    joblib.dump(artifacts, output_path)

    return True
