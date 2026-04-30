"""
ML Models - Contains fraud detection models and training logic.

Improvements for imbalanced datasets:
- SMOTE oversampling
- class_weight='balanced'
- Threshold adjustment (default 0.2 instead of 0.5)
- XGBoost model added
- All metrics: Precision, Recall, F1, ROC AUC, PR AUC
"""

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    confusion_matrix, classification_report, roc_curve, auc as sklearn_auc,
    precision_recall_curve, average_precision_score
)
import joblib
import os
import warnings
warnings.filterwarnings('ignore')

# Try to import XGBoost
try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

# Try to import SMOTE from imblearn
try:
    from imblearn.over_sampling import SMOTE
    HAS_SMOTE = True
except ImportError:
    HAS_SMOTE = False

try:
    from fraud_app.ml.nn_model import FraudMLP, HAS_MLP
except ImportError:
    HAS_MLP = False


class FraudDetectionModels:
    """
    Contains and manages fraud detection machine learning models.

    Handles imbalanced datasets using:
    - SMOTE oversampling (if available)
    - class_weight='balanced' for models that support it
    - Threshold adjustment for predictions
    """

    def __init__(self, threshold=0.2):
        """
        Initialize the models container.

        Args:
            threshold: Prediction threshold (default 0.2 for imbalanced data)
        """
        self.models = {}
        self.model_scores = {}
        self.best_model_name = None
        self.best_model = None
        self.is_trained = False
        self.threshold = threshold
        self.scaler = None  # Will be set during training
        self.smote_applied = False

    def train_logistic_regression(self, X_train, y_train, class_weight='balanced'):
        """Train Logistic Regression model with balanced class weights."""
        model = LogisticRegression(
            class_weight=class_weight,
            max_iter=1000,
            random_state=42,
            n_jobs=-1,
            solver='lbfgs',
            C=1.0
        )
        model.fit(X_train, y_train)
        self.models['Logistic Regression'] = model
        return model

    def train_random_forest(self, X_train, y_train, class_weight='balanced'):
        """Train Random Forest model with balanced class weights."""
        model = RandomForestClassifier(
            n_estimators=150,
            class_weight=class_weight,
            max_depth=15,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        )
        model.fit(X_train, y_train)
        self.models['Random Forest'] = model
        return model

    def train_gradient_boosting(self, X_train, y_train, sample_weight=None):
        """Train Gradient Boosting model."""
        # Calculate sample weights for imbalanced data
        if sample_weight is not None:
            model = GradientBoostingClassifier(
                n_estimators=150,
                max_depth=6,
                learning_rate=0.1,
                min_samples_split=5,
                min_samples_leaf=2,
                random_state=42
            )
        else:
            model = GradientBoostingClassifier(
                n_estimators=150,
                max_depth=6,
                learning_rate=0.1,
                min_samples_split=5,
                min_samples_leaf=2,
                random_state=42
            )
        model.fit(X_train, y_train, sample_weight=sample_weight)
        self.models['Gradient Boosting'] = model
        return model

    def train_xgboost(self, X_train, y_train, scale_pos_weight=None):
        """
        Train XGBoost model.
        XGBoost is excellent for imbalanced datasets with scale_pos_weight parameter.
        """
        if not HAS_XGBOOST:
            return None

        # Calculate scale_pos_weight for imbalanced data
        if scale_pos_weight is None:
            neg_count = np.sum(y_train == 0)
            pos_count = np.sum(y_train == 1)
            if pos_count > 0:
                scale_pos_weight = neg_count / pos_count

        model = xgb.XGBClassifier(
            n_estimators=150,
            max_depth=6,
            learning_rate=0.1,
            scale_pos_weight=scale_pos_weight,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            n_jobs=-1,
            use_label_encoder=False,
            eval_metric='logloss'
        )
        model.fit(X_train, y_train)
        self.models['XGBoost'] = model
        return model

    def apply_smote(self, X_train, y_train):
        """
        Apply SMOTE oversampling to handle class imbalance.

        Returns:
            Tuple of (X_resampled, y_resampled, was_applied)
        """
        if not HAS_SMOTE:
            return X_train, y_train, False

        try:
            smote = SMOTE(random_state=42)
            X_resampled, y_resampled = smote.fit_resample(X_train, y_train)
            self.smote_applied = True
            return X_resampled, y_resampled, True
        except Exception as e:
            warnings.warn(f"SMOTE failed: {str(e)}. Using original data.")
            return X_train, y_train, False

    def train_all_models(self, X_train, y_train, use_smote=True, class_weight='balanced'):
        """
        Train all available models with imbalance handling.

        Args:
            X_train: Training features
            y_train: Training labels
            use_smote: Whether to apply SMOTE oversampling
            class_weight: Class weight for models that support it

        Returns:
            Tuple of (success, message)
        """
        # Apply SMOTE if requested
        if use_smote:
            X_train_resampled, y_train_resampled, smote_applied = self.apply_smote(X_train, y_train)
            if smote_applied:
                print(f"SMOTE applied. Original: {len(X_train)}, Resampled: {len(X_train_resampled)}")
                print(f"Class distribution after SMOTE: {np.bincount(y_train_resampled)}")
        else:
            X_train_resampled = X_train
            y_train_resampled = y_train

        # Calculate sample weights for gradient boosting
        neg_count = np.sum(y_train_resampled == 0)
        pos_count = np.sum(y_train_resampled == 1)
        sample_weights = np.where(y_train_resampled == 1,
                                   neg_count / pos_count,
                                   1.0)

        # Train Logistic Regression
        self.train_logistic_regression(X_train_resampled, y_train_resampled, class_weight)

        # Train Random Forest
        self.train_random_forest(X_train_resampled, y_train_resampled, class_weight)

        # Train Gradient Boosting with sample weights
        self.train_gradient_boosting(X_train_resampled, y_train_resampled, sample_weights)

        # Train XGBoost if available
        if HAS_XGBOOST:
            scale_pos_weight = neg_count / pos_count if pos_count > 0 else 1.0
            self.train_xgboost(X_train_resampled, y_train_resampled, scale_pos_weight)

        if HAS_MLP:
            print("Training Neural Network (MLP)...")
            nn = FraudMLP()
            nn.train(X_train_resampled, y_train_resampled)
            self.models['Neural Network'] = nn.model

        self.is_trained = True

        return True, "All models trained successfully with imbalance handling"

    def predict_with_threshold(self, model, X, threshold=None):
        """
        Make predictions with custom threshold.

        For imbalanced datasets, using a lower threshold (e.g., 0.2) instead of
        the default 0.5 helps catch more fraud cases (higher recall) at the
        cost of some precision.
        """
        if threshold is None:
            threshold = self.threshold

        if hasattr(model, 'predict_proba'):
            probabilities = model.predict_proba(X)[:, 1]
            predictions = (probabilities >= threshold).astype(int)
            return predictions, probabilities
        elif hasattr(model, 'decision_function'):
            scores = model.decision_function(X)
            predictions = (scores >= threshold).astype(int)
            return predictions, scores
        else:
            # Fallback to default predict
            predictions = model.predict(X)
            return predictions, None

    def evaluate_model(self, model_name, X_test, y_test, threshold=None):
        """
        Evaluate a single model and return comprehensive metrics.

        Metrics include:
        - Accuracy (misleading for imbalanced data, but included)
        - Precision, Recall, F1 Score
        - ROC AUC
        - PR AUC (Precision-Recall AUC - better for imbalanced data)
        - Confusion Matrix

        Args:
            model_name: Name of the model to evaluate
            X_test: Test features
            y_test: Test labels
            threshold: Custom prediction threshold

        Returns:
            Dictionary of metrics
        """
        if model_name not in self.models:
            return None

        model = self.models[model_name]

        # Use custom threshold for predictions
        y_pred, y_pred_proba = self.predict_with_threshold(model, X_test, threshold)

        # Calculate standard metrics (with default 0.5 threshold for comparison)
        y_pred_default = model.predict(X_test)
        accuracy_default = accuracy_score(y_test, y_pred_default)

        # Calculate metrics with custom threshold
        accuracy = accuracy_score(y_test, y_pred)
        precision = precision_score(y_test, y_pred, zero_division=0)
        recall = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)

        # Confusion matrix
        cm = confusion_matrix(y_test, y_pred)

        # Confusion matrix with default threshold for comparison
        cm_default = confusion_matrix(y_test, y_pred_default)

        # ROC curve and AUC
        roc_data = None
        auc_score = None
        if y_pred_proba is not None:
            fpr, tpr, _ = roc_curve(y_test, y_pred_proba)
            auc_score = sklearn_auc(fpr, tpr)
            roc_data = {'fpr': fpr.tolist(), 'tpr': tpr.tolist()}

        # Precision-Recall curve and PR AUC (Area Under PR Curve)
        # PR AUC is better than ROC AUC for imbalanced datasets
        pr_data = None
        avg_precision = None
        pr_auc = None
        if y_pred_proba is not None:
            precision_curve, recall_curve, _ = precision_recall_curve(y_test, y_pred_proba)
            avg_precision = average_precision_score(y_test, y_pred_proba)
            # Calculate PR AUC (Area Under Precision-Recall Curve)
            pr_auc = sklearn_auc(recall_curve, precision_curve)
            pr_data = {
                'precision': precision_curve.tolist(),
                'recall': recall_curve.tolist()
            }

        scores = {
            # Standard metrics (with custom threshold)
            'accuracy': round(accuracy, 4),
            'precision': round(precision, 4),
            'recall': round(recall, 4),
            'f1_score': round(f1, 4),

            # Metrics with default threshold (for comparison)
            'accuracy_default': round(accuracy_default, 4),

            # AUC metrics
            'auc_score': round(auc_score, 4) if auc_score else None,
            'pr_auc': round(pr_auc, 4) if pr_auc else None,
            'average_precision': round(avg_precision, 4) if avg_precision else None,

            # Confusion matrices
            'confusion_matrix': cm.tolist(),
            'confusion_matrix_default': cm_default.tolist(),

            # Curve data for visualizations
            'roc_data': roc_data,
            'pr_data': pr_data,

            # Threshold used
            'threshold': threshold if threshold else self.threshold,
        }

        return scores

    def evaluate_all_models(self, X_test, y_test, threshold=None):
        """
        Evaluate all trained models and return comparison.

        Args:
            X_test: Test features
            y_test: Test labels
            threshold: Custom prediction threshold

        Returns:
            Dictionary of model scores
        """
        if not self.is_trained:
            return None

        for model_name in self.models:
            self.model_scores[model_name] = self.evaluate_model(
                model_name, X_test, y_test, threshold
            )

        return self.model_scores

    def get_best_model(self, metric='f1_score'):
        """
        Get the best performing model based on specified metric.

        For imbalanced datasets, F1 Score or PR AUC are better metrics
        than accuracy or ROC AUC.

        Args:
            metric: Metric to use for comparison ('f1_score', 'pr_auc', 'recall')

        Returns:
            Tuple of (best_model_name, best_model)
        """
        if not self.model_scores:
            return None, None

        best_score = -1
        best_name = None

        for model_name, scores in self.model_scores.items():
            score = scores.get(metric, 0)
            if score and score > best_score:
                best_score = score
                best_name = model_name

        self.best_model_name = best_name
        self.best_model = self.models[best_name]

        return best_name, self.best_model

    def predict(self, X, model_name=None, threshold=None):
        """
        Make prediction using specified model or best model.

        Args:
            X: Feature input
            model_name: Name of model to use (default: best model)
            threshold: Custom threshold (default: class threshold)

        Returns:
            Dictionary with prediction and probability
        """
        if model_name is None:
            _, model = self.get_best_model()
        else:
            model = self.models.get(model_name)

        if model is None:
            return None

        predictions, probabilities = self.predict_with_threshold(
            model, X, threshold
        )

        return {
            'prediction': int(predictions[0]),
            'probability': float(probabilities[0]) * 100 if probabilities is not None else None,
            'model_used': self.best_model_name or model_name,
            'threshold_used': threshold if threshold else self.threshold
        }

    def get_feature_importance(self, model_name=None):
        """
        Get feature importance from the model.

        Args:
            model_name: Name of model (default: best model)

        Returns:
            Array of feature importances
        """
        if model_name is None:
            model_name = self.best_model_name

        if model_name not in self.models:
            return None

        model = self.models[model_name]

        # For tree-based models (RF, GB, XGBoost)
        if hasattr(model, 'feature_importances_'):
            importances = model.feature_importances_
        # For linear models (Logistic Regression)
        elif hasattr(model, 'coef_'):
            # Use absolute values of coefficients
            importances = np.abs(model.coef_[0])
        else:
            return None

        return importances

    def get_all_roc_curves(self):
        """
        Get ROC curve data for all models.

        Returns:
            Dictionary with model names and their ROC data
        """
        roc_curves = {}
        for model_name, scores in self.model_scores.items():
            if scores.get('roc_data'):
                roc_curves[model_name] = scores['roc_data']
        return roc_curves

    def get_all_pr_curves(self):
        """
        Get Precision-Recall curve data for all models.

        Returns:
            Dictionary with model names and their PR curve data
        """
        pr_curves = {}
        for model_name, scores in self.model_scores.items():
            if scores.get('pr_data'):
                pr_curves[model_name] = scores['pr_data']
        return pr_curves

    def save_model(self, filepath, model_name=None):
        """
        Save the best model to a file.

        Args:
            filepath: Path to save the model
            model_name: Name of model to save (default: best model)

        Returns:
            Tuple of (success, message)
        """
        if model_name is None:
            _, model = self.get_best_model()
        else:
            model = self.models.get(model_name)

        if model is None:
            return False, "No model to save"

        try:
            joblib.dump(model, filepath)
            return True, f"Model saved to {filepath}"
        except Exception as e:
            return False, f"Error saving model: {str(e)}"

    def load_model(self, filepath):
        """
        Load a model from a file.

        Args:
            filepath: Path to the model file

        Returns:
            Tuple of (success, message)
        """
        try:
            model = joblib.load(filepath)
            self.models['Loaded Model'] = model
            self.is_trained = True
            return True, f"Model loaded from {filepath}"
        except Exception as e:
            return False, f"Error loading model: {str(e)}"

    def get_model_scores(self):
        """Return model evaluation scores."""
        return self.model_scores

    def get_best_model_name(self):
        """Return the name of the best model."""
        return self.best_model_name


# =============================================================================
# WHY ACCURACY IS MISLEADING FOR IMBALANCED DATASETS
# =============================================================================
"""
EXPLANATION: Why Accuracy is Misleading for Imbalanced Datasets

In a typical fraud detection dataset, fraud cases might be only 0.5-2% of all
transactions. Consider this example:

- 100,000 total transactions
- 500 fraud cases (0.5%)
- 99,500 legitimate transactions

A naive model that predicts ALL transactions as "not fraud" would achieve:
- Accuracy = 99,500 / 100,000 = 99.5%

This looks great, but the model is completely useless because it:
- Misses ALL 500 fraud cases (0% recall)
- Has 0% precision for fraud detection

This is why we need to look at:
1. RECALL (Sensitivity): What % of actual frauds did we catch?
   - Critical for fraud detection - we want to minimize missed frauds

2. PRECISION: Of all transactions predicted as fraud, how many are actual frauds?
   - Important to avoid blocking legitimate transactions

3. F1 SCORE: Harmonic mean of precision and recall
   - Balances both metrics

4. PR AUC (Precision-Recall AUC): Better than ROC AUC for imbalanced data
   - ROC AUC can be misleading when the negative class dominates

5. ROC AUC: Still useful, but PR AUC is more informative for imbalanced data
"""
