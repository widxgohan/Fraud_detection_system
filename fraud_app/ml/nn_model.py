import joblib
import numpy as np

try:
    from sklearn.inspection import permutation_importance
    from sklearn.neural_network import MLPClassifier
    HAS_MLP = True
except ImportError:
    permutation_importance = None
    MLPClassifier = None
    HAS_MLP = False


class FraudMLP:
    """Scikit-learn MLP fraud classifier used as a lightweight neural network."""

    def __init__(self):
        if not HAS_MLP:
            raise ImportError(
                "scikit-learn neural_network is unavailable. "
                "Install scikit-learn>=1.3.0 to use FraudMLP."
            )

        self.model = MLPClassifier(
            hidden_layer_sizes=(128, 64, 32),
            activation="relu",
            solver="adam",
            alpha=0.001,
            batch_size=256,
            learning_rate="adaptive",
            max_iter=200,
            early_stopping=True,
            validation_fraction=0.1,
            random_state=42,
        )
        self._importance_X = None
        self._importance_y = None

    def train(self, X_train, y_train):
        self.model.fit(X_train, y_train)
        sample_size = min(1000, len(X_train))
        self._importance_X = np.asarray(X_train)[:sample_size]
        self._importance_y = np.asarray(y_train)[:sample_size]
        return self

    def predict_proba(self, X):
        proba = self.model.predict_proba(X)
        return np.asarray(proba)[:, 1]

    def predict(self, X):
        return self.model.predict(X)

    def get_feature_importance(self, feature_columns, X=None, y=None, n_repeats=5):
        X = self._importance_X if X is None else X
        y = self._importance_y if y is None else y
        if X is None or y is None:
            raise ValueError(
                "Permutation importance requires data. Train FraudMLP first "
                "or pass X and y explicitly."
            )

        result = permutation_importance(
            self.model,
            X,
            y,
            n_repeats=n_repeats,
            random_state=42,
            n_jobs=-1,
            scoring="average_precision",
        )
        importances = result.importances_mean
        return [
            {
                "feature": feature_columns[i] if i < len(feature_columns) else f"feature_{i}",
                "importance": float(importances[i]),
            }
            for i in np.argsort(importances)[::-1]
        ]

    def save(self, path):
        joblib.dump(self, path)

    def load(self, path):
        loaded = joblib.load(path)
        if isinstance(loaded, FraudMLP):
            self.model = loaded.model
            self._importance_X = loaded._importance_X
            self._importance_y = loaded._importance_y
        else:
            self.model = loaded
            self._importance_X = None
            self._importance_y = None
        return self
