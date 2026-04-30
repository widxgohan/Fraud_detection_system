"""
ML Pipeline - Ensemble Model with Majority Voting.

Features:
- Ensemble of Logistic Regression, Random Forest, XGBoost
- Majority voting (or weighted probability)
- Offline training, runtime prediction only
- Saves: model.joblib, processor.joblib, features.json
"""

import os
import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    confusion_matrix, roc_curve, auc as sklearn_auc,
    precision_recall_curve, average_precision_score
)
import joblib
import hashlib
import warnings
warnings.filterwarnings('ignore')

# Try to import XGBoost
try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False


class EnsembleFraudDetector:
    """
    Ensemble fraud detection model using majority voting.

    Combines:
    - Logistic Regression
    - Random Forest
    - XGBoost

    Final prediction = majority vote of all models
    """

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not EnsembleFraudDetector._initialized:
            self.models = {}
            self.scaler = None
            self.label_encoders = {}
            self.feature_columns = []
            self.is_fitted = False
            self.dataset_hash = None
            self.model_scores = {}
            self.threshold = 0.5
            self.nn_model = None
            EnsembleFraudDetector._initialized = True

    @classmethod
    def get_instance(cls):
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def train(self, X_train, y_train, use_smote=True):
        """
        Train all models in the ensemble.

        Args:
            X_train: Training features (numpy array or DataFrame)
            y_train: Training labels
            use_smote: Whether to apply SMOTE for class balancing
        """
        # Store data dimensions
        if hasattr(X_train, 'shape'):
            n_features = X_train.shape[1]
        else:
            n_features = len(X_train[0])

        # Create scaler
        self.scaler = StandardScaler()
        X_train_scaled = self.scaler.fit_transform(X_train)

        # Handle class imbalance with SMOTE
        if use_smote:
            try:
                from imblearn.over_sampling import SMOTE
                n_majority = int(np.sum(y_train == 0))
                n_minority = int(np.sum(y_train == 1))
                target_minority = max(n_minority, int(n_majority * 0.10))
                sampling_strategy = min(target_minority / n_majority, 1.0)
                smote = SMOTE(random_state=42, sampling_strategy=sampling_strategy)
                X_train_scaled, y_train = smote.fit_resample(X_train_scaled, y_train)
                print(f"SMOTE applied. Fraud: {n_minority} → {int(np.sum(y_train==1))}, total: {len(X_train_scaled)}")
            except ImportError:
                print("imblearn not available, using class weights instead")
                # Calculate class weights
        neg_count = np.sum(y_train == 0)
        pos_count = np.sum(y_train == 1)
        scale_pos_weight = neg_count / pos_count if pos_count > 0 else 1.0

        # 1. Train Logistic Regression
        print("Training Logistic Regression...")
        lr = LogisticRegression(
            class_weight='balanced',
            max_iter=200,
            random_state=42,
            n_jobs=-1,
            solver='saga',
            C=1.0,
            tol=1e-3
        )
        lr.fit(X_train_scaled, y_train)
        self.models['Logistic Regression'] = lr

        # 2. Train Random Forest
        print("Training Random Forest...")
        rf = RandomForestClassifier(
            n_estimators=50,
            class_weight='balanced',
            max_depth=10,
            min_samples_split=10,
            min_samples_leaf=4,
            max_features='sqrt',
            random_state=42,
            n_jobs=-1
        )
        rf.fit(X_train_scaled, y_train)
        self.models['Random Forest'] = rf

        # 3. Train XGBoost
        if HAS_XGBOOST:
            print("Training XGBoost...")
            xgb_model = xgb.XGBClassifier(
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
            xgb_model.fit(X_train_scaled, y_train)
            self.models['XGBoost'] = xgb_model
        else:
            # Fallback to Gradient Boosting
            from sklearn.ensemble import GradientBoostingClassifier
            print("Training Gradient Boosting (fallback)...")
            gb = GradientBoostingClassifier(
                n_estimators=150,
                max_depth=6,
                learning_rate=0.1,
                random_state=42
            )
            gb.fit(X_train_scaled, y_train)
            self.models['Gradient Boosting'] = gb

        try:
            from fraud_app.ml.nn_model import FraudMLP, HAS_MLP
        except ImportError:
            HAS_MLP = False

        if HAS_MLP:
            print("Training Neural Network (MLP)...")
            nn = FraudMLP()
            nn.train(X_train_scaled, y_train)
            self.models['Neural Network'] = nn
            self.nn_model = nn

        self.is_fitted = True
        print(f"Ensemble trained with {len(self.models)} models")
        return True

    def predict_proba(self, X):
        """
        Get probability predictions from all models.

        Returns:
            Dictionary with model names and their probabilities
        """
        if not self.is_fitted:
            raise ValueError("Model not trained")

        X_scaled = self.scaler.transform(X)
        probabilities = {}

        for model_name, model in self.models.items():
            if hasattr(model, 'predict_proba'):
                proba = np.asarray(model.predict_proba(X_scaled))
                if proba.ndim == 2 and proba.shape[1] >= 2:
                    probabilities[model_name] = proba[:, 1]
                else:
                    probabilities[model_name] = proba.reshape(-1)

        return probabilities

    def predict_with_ensemble(self, X, threshold=0.5):
        """
        Make ensemble prediction using majority voting.

        Args:
            X: Input features
            threshold: Risk threshold for individual models

        Returns:
            Dictionary with prediction results
        """
        if not self.is_fitted:
            return {'error': 'Model not trained'}

        try:
            # Get probabilities from all models
            probabilities = self.predict_proba(X)

            # Calculate average probability
            avg_proba = np.mean(list(probabilities.values()), axis=0)

            # Get predictions from each model
            predictions = {}
            for model_name, proba in probabilities.items():
                predictions[model_name] = (proba >= threshold).astype(int)

            # Majority voting
            votes = np.array(list(predictions.values()))
            final_prediction = (np.sum(votes, axis=0) >= len(predictions) / 2).astype(int)

            # Calculate risk level
            risk_level = self._get_risk_level(avg_proba)

            # Get individual model predictions for explanation
            model_predictions = {
                name: int(pred[0]) for name, pred in predictions.items()
            }

            return {
                'prediction': int(final_prediction[0]),
                'probability': float(avg_proba[0]),
                'risk_level': risk_level,
                'model_votes': model_predictions,
                'model_probabilities': {name: float(proba[0]) for name, proba in probabilities.items()}
            }

        except Exception as e:
            return {'error': str(e)}

    def _get_risk_level(self, probability):
        """Convert probability to risk level."""
        prob = probability[0] if hasattr(probability, '__len__') else probability
        if prob < 0.4:
            return 'LOW'
        elif prob < 0.7:
            return 'MEDIUM'
        else:
            return 'HIGH'

    def get_explanation(self, X, feature_names=None):
        """
        Generate explanation for prediction.

        Uses feature importance and rule-based explanations.
        """
        if not self.is_fitted:
            return {'error': 'Model not trained'}

        try:
            X_scaled = self.scaler.transform(X)
            explanations = []

            # Get feature importance from Random Forest (most interpretable)
            if 'Random Forest' in self.models:
                rf = self.models['Random Forest']
                importances = rf.feature_importances_

                if feature_names is None:
                    feature_names = [f"feature_{i}" for i in range(len(importances))]

                # Sort by importance
                indices = np.argsort(importances)[::-1]
                for i in indices[:5]:
                    explanations.append({
                        'feature': feature_names[i],
                        'importance': float(importances[i]),
                        'direction': 'higher' if importances[i] > 0.1 else 'normal'
                    })

            # Add rule-based explanations
            # (This would be enhanced with SHAP if available)
            rule_explanations = self._generate_rule_explanations(X)
            explanations.extend(rule_explanations)

            return {'explanations': explanations[:5]}

        except Exception as e:
            return {'error': str(e)}

    def _generate_rule_explanations(self, X):
        """Generate rule-based explanations for the transaction."""
        # This is a placeholder - in production, use SHAP
        # For now, return basic explanations based on common fraud indicators
        explanations = []

        # Map feature indices to explanations
        # This would need to be customized based on actual feature names
        explanations.append({
            'feature': 'amount',
            'importance': 0.3,
            'reason': 'Transaction amount analysis'
        })

        return explanations

    def evaluate(self, X_test, y_test):
        """Evaluate the ensemble model."""
        if not self.is_fitted:
            return None

        predictions = self.predict_with_ensemble(X_test)
        y_pred = np.array([predictions['prediction']])

        metrics = {
            'accuracy': accuracy_score(y_test, y_pred),
            'precision': precision_score(y_test, y_pred, zero_division=0),
            'recall': recall_score(y_test, y_pred, zero_division=0),
            'f1_score': f1_score(y_test, y_pred, zero_division=0),
            'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
        }

        # Calculate AUC
        proba = predictions['probability']
        if proba is not None:
            fpr, tpr, _ = roc_curve(y_test, [proba])
            metrics['auc_score'] = sklearn_auc(fpr, tpr)

        return metrics

    def save(self, directory):
        """
        Save the ensemble model and processor.

        Saves:
        - model.joblib: All trained models
        - processor.joblib: Scaler, encoders, feature columns
        - features.json: Feature names and configuration
        """
        if not self.is_fitted:
            return False, "Model not trained"

        os.makedirs(directory, exist_ok=True)

        try:
            # Save models
            model_path = os.path.join(directory, 'model.joblib')
            joblib.dump(self.models, model_path)

            # Save processor
            processor_data = {
                'scaler': self.scaler,
                'label_encoders': self.label_encoders,
                'feature_columns': self.feature_columns,
                'threshold': self.threshold,
                'dataset_hash': self.dataset_hash,
            }
            processor_path = os.path.join(directory, 'processor.joblib')
            joblib.dump(processor_data, processor_path)

            # Save features.json
            features_info = {
                'feature_columns': self.feature_columns,
                'threshold': self.threshold,
                'models': list(self.models.keys()),
                'dataset_hash': self.dataset_hash,
            }
            features_path = os.path.join(directory, 'features.json')
            with open(features_path, 'w') as f:
                json.dump(features_info, f, indent=2)

            return True, f"Model saved to {directory}"

        except Exception as e:
            return False, f"Error saving model: {str(e)}"

    def load(self, directory):
        """
        Load pre-trained model and processor.

        Loads:
        - model.joblib: Trained models
        - processor.joblib: Scaler, encoders
        - features.json: Feature configuration
        """
        try:
            # Load models
            model_path = os.path.join(directory, 'model.joblib')
            if not os.path.exists(model_path):
                return False, f"Model file not found: {model_path}"
            self.models = joblib.load(model_path)
            self.nn_model = self.models.get('Neural Network')

            # Load processor
            processor_path = os.path.join(directory, 'processor.joblib')
            if not os.path.exists(processor_path):
                return False, f"Processor file not found: {processor_path}"
            processor_data = joblib.load(processor_path)
            self.scaler = processor_data['scaler']
            self.label_encoders = processor_data.get('label_encoders', {})
            self.feature_columns = processor_data['feature_columns']
            self.threshold = processor_data.get('threshold', 0.5)
            self.dataset_hash = processor_data.get('dataset_hash')

            # Load features.json
            features_path = os.path.join(directory, 'features.json')
            if os.path.exists(features_path):
                with open(features_path, 'r') as f:
                    features_info = json.load(f)
                    if self.feature_columns is None:
                        self.feature_columns = features_info.get('feature_columns', [])

            self.is_fitted = True
            return True, f"Model loaded from {directory}"

        except Exception as e:
            return False, f"Error loading model: {str(e)}"

    def load_and_preprocess(self, file_path=None, use_sample=False):
        """
        Load dataset and preprocess for training.

        Args:
            file_path: Path to CSV file (optional if use_sample=True)
            use_sample: If True, generate sample data instead of loading from file

        Returns:
            (success, message) tuple
        """
        try:
            from ..services.data_processor import DataProcessor

            dp = DataProcessor()

            if use_sample:
                success, msg = dp.generate_sample_data(50000)
            elif file_path:
                success, msg = dp.load_data(file_path)
            else:
                return False, "No file path or sample data specified"

            if not success:
                return False, msg

            success, msg = dp.preprocess_data(handle_imbalance='class_weight', scale_features=False)

            if not success:
                return False, msg

            self.data_processor = dp
            self.feature_columns = dp.get_feature_names()
            self.scaler = dp.scaler
            self.label_encoders = dp.label_encoders

            return True, "Data loaded and preprocessed successfully"

        except Exception as e:
            return False, f"Error loading data: {str(e)}"

    def get_dataset_statistics(self):
        """Get statistics from the loaded dataset."""
        if hasattr(self, 'data_processor') and self.data_processor.df is not None:
            return self.data_processor.get_dataset_statistics()
        return None

    def get_model_scores(self):
        """Get model performance scores."""
        if not self.is_fitted or not hasattr(self, 'model_scores'):
            return getattr(self, 'model_scores', None)
        return self.model_scores

    def get_best_model_name(self):
        """Get the name of the best performing model."""
        scores = self.get_model_scores()
        if not scores:
            return None
        best_model = max(scores.items(), key=lambda x: x[1].get('f1_score', 0))
        return best_model[0]
    

    def train_models(self):
        if not hasattr(self, 'data_processor') or self.data_processor.df is None:
            return False, "No data loaded", None

        try:
            X_train, X_test, y_train, y_test = self.data_processor.get_preprocessed_data()

            y_test = np.asarray(y_test).astype(int)
            y_train = np.asarray(y_train).astype(int)

            # Train all models
            self.train(X_train, y_train, use_smote=True)

            # Scale test data
            X_test_scaled = self.scaler.transform(X_test)

            self.model_scores = {}

        # ✅ LOOP START
            for model_name, model in self.models.items():
                y_score = None

                # 1. Get probability scores first
                if hasattr(model, 'predict_proba'):
                    try:
                        proba = np.asarray(model.predict_proba(X_test_scaled))
                        if proba is not None and proba.ndim == 2 and proba.shape[1] >= 2:
                            y_score = proba[:, 1]
                        elif proba is not None and proba.ndim == 1:
                            y_score = proba
                    except:
                        y_score = None

                # 2. Fallback to decision_function
                if y_score is None and hasattr(model, 'decision_function'):
                    try:
                        decision = np.asarray(model.decision_function(X_test_scaled)).astype(float)
                        dec_min, dec_max = np.min(decision), np.max(decision)
                        if dec_max > dec_min:
                            y_score = (decision - dec_min) / (dec_max - dec_min)
                        else:
                            y_score = np.zeros_like(decision)
                    except:
                        y_score = None

                # 3. Apply threshold AFTER computing y_score
                threshold = 0.3

                if y_score is not None:
                    y_pred = (y_score >= threshold).astype(int)
                else:
                    y_pred = model.predict(X_test_scaled)

                # Metrics
                scores = {
                    'accuracy': float(accuracy_score(y_test, y_pred)),
                    'precision': float(precision_score(y_test, y_pred, zero_division=0)),
                    'recall': float(recall_score(y_test, y_pred, zero_division=0)),
                    'f1_score': float(f1_score(y_test, y_pred, zero_division=0)),
                    'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
                }

                # Curves
                if y_score is not None and np.unique(y_test).size > 1:
                    try:
                        fpr, tpr, _ = roc_curve(y_test, y_score)
                        prec_curve, rec_curve, _ = precision_recall_curve(y_test, y_score)
                        scores['auc_score'] = float(sklearn_auc(fpr, tpr))

                        scores['roc_data'] = {
                            'fpr': fpr.tolist(),
                            'tpr': tpr.tolist(),
                            'auc': float(sklearn_auc(fpr, tpr)),
                        }

                        scores['pr_data'] = {
                            'precision': prec_curve.tolist(),
                            'recall': rec_curve.tolist(),
                        }

                    except:
                        scores['roc_data'] = {'fpr': [], 'tpr': [], 'auc': 0}
                        scores['pr_data'] = {'precision': [], 'recall': []}
                else:
                    scores['roc_data'] = {'fpr': [], 'tpr': [], 'auc': 0}
                    scores['pr_data'] = {'precision': [], 'recall': []}

                # Distribution
                unique_preds, pred_counts = np.unique(y_pred, return_counts=True)
                scores['prediction_distribution'] = {
                    str(int(cls)): int(cnt) for cls, cnt in zip(unique_preds, pred_counts)
                }

                scores['y_test_class_count'] = int(np.unique(y_test).size)

                # ✅ SAVE PER MODEL
                self.model_scores[model_name] = scores

        # ✅ RETURN AFTER LOOP
            return True, "Models trained successfully", self.model_scores

        except Exception as e:
         return False, f"Training error: {str(e)}", None
    # def train_models(self):
    #     """
    #     Train all models in the ensemble.

    #     Returns:
    #         (success, message, model_scores) tuple
    #     """
    #     if not hasattr(self, 'data_processor') or self.data_processor.df is None:
    #         return False, "No data loaded", None

    #     try:
    #         X_train, X_test, y_train, y_test = self.data_processor.get_preprocessed_data()
    #         y_test = np.asarray(y_test).astype(int)
    #         y_train = np.asarray(y_train).astype(int)
    #         # X_train, X_test, y_train, y_test = self.data_processor.get_preprocessed_data()
    #         # y_test = np.asarray(y_test)

    #         # Train the ensemble
    #         self.train(X_train, y_train, use_smote=True)

    #         X_test_scaled = self.scaler.transform(X_test)

    #         # Evaluate and store scores
    #         self.model_scores = {}
    #         for model_name, model in self.models.items():
    #             y_pred = model.predict(X_test_scaled)
    #             from sklearn.metrics import precision_score, recall_score, f1_score, accuracy_score

    #             # Build a continuous fraud score for curve metrics.
    #             # ROC/PR must use probabilities (or decision scores), not hard labels.
    #             y_score = None
    #             if hasattr(model, 'predict_proba'):
    #                 try:
    #                     proba = model.predict_proba(X_test_scaled)
    #                     if proba is not None and len(proba.shape) == 2 and proba.shape[1] >= 2:
    #                         y_score = proba[:, 1]
    #                 except Exception:
    #                     y_score = None

    #             if y_score is None and hasattr(model, 'decision_function'):
    #                 try:
    #                     decision = model.decision_function(X_test_scaled)
    #                     decision = np.asarray(decision).astype(float)
    #                     # Normalize decision scores to [0, 1] for consistent charting.
    #                     dec_min, dec_max = float(np.min(decision)), float(np.max(decision))
    #                     if dec_max > dec_min:
    #                         y_score = (decision - dec_min) / (dec_max - dec_min)
    #                     else:
    #                         y_score = np.zeros_like(decision, dtype=float)
    #                 except Exception:
    #                     y_score = None

    #             scores = {
    #                 'accuracy': float(accuracy_score(y_test, y_pred)),
    #                 'precision': float(precision_score(y_test, y_pred, zero_division=0)),
    #                 'recall': float(recall_score(y_test, y_pred, zero_division=0)),
    #                 'f1_score': float(f1_score(y_test, y_pred, zero_division=0)),
    #                 'confusion_matrix': confusion_matrix(y_test, y_pred).tolist(),
    #             }

    #             # Compute ROC/PR only when both classes are present in y_test.
    #             # If y_test has a single class, sklearn curve functions are undefined.
    #             if y_score is not None and np.unique(y_test).size > 1:
    #                 try:
    #                     fpr, tpr, _ = roc_curve(y_test, y_score)
    #                     precision_curve, recall_curve, _ = precision_recall_curve(y_test, y_score)
    #                     roc_auc = sklearn_auc(fpr, tpr)
    #                     pr_auc = sklearn_auc(recall_curve, precision_curve)
    #                     avg_precision = average_precision_score(y_test, y_score)

    #                     scores['auc_score'] = float(roc_auc)
    #                     scores['pr_auc'] = float(pr_auc)
    #                     scores['average_precision'] = float(avg_precision)
    #                     scores['roc_data'] = {
    #                         'fpr': [float(v) for v in fpr.tolist()],
    #                         'tpr': [float(v) for v in tpr.tolist()],
    #                         'auc': float(roc_auc),
    #                     }
    #                     scores['pr_data'] = {
    #                         'precision': [float(v) for v in precision_curve.tolist()],
    #                         'recall': [float(v) for v in recall_curve.tolist()],
    #                     }
    #                 except Exception:
    #                     # Keep core metrics even if curve computation fails.
    #                     scores['roc_data'] = None
    #                     scores['pr_data'] = None
    #             else:
    #                 scores['roc_data'] = None
    #                 scores['pr_data'] = None

    #             # Minimal diagnostics to catch silent "all one class" problems.
    #             unique_preds, pred_counts = np.unique(y_pred, return_counts=True)
    #             scores['prediction_distribution'] = {
    #                 str(int(cls)): int(cnt) for cls, cnt in zip(unique_preds, pred_counts)
    #             }
    #             scores['y_test_class_count'] = int(np.unique(y_test).size)

    #             self.model_scores[model_name] = scores

    #         return True, "Models trained successfully", self.model_scores

    #     except Exception as e:
    #         return False, f"Training error: {str(e)}", None

    def transform_input(self, input_dict):
        """Transform input data for prediction."""
        try:
            # Create DataFrame from input
            import pandas as pd
            df_input = pd.DataFrame([input_dict])

            # Ensure all feature columns exist
            for col in self.feature_columns:
                if col not in df_input.columns:
                    df_input[col] = 0

            # Encode categorical variables
            for col in self.feature_columns:
                if col in df_input.columns:
                    if col in self.label_encoders:
                        le = self.label_encoders[col]
                        val = df_input[col].iloc[0]
                        if val in le.classes_:
                            df_input[col] = le.transform([val])[0]
                        else:
                            df_input[col] = 0

            # Scale
            X = df_input[self.feature_columns]
            X_scaled = self.scaler.transform(X)

            return X_scaled

        except Exception as e:
            raise ValueError(f"Error transforming input: {str(e)}")

    def predict(self, input_dict):
        """
        Make prediction from input dictionary.

        Args:
            input_dict: Dictionary with feature values

        Returns:
            Dictionary with prediction results
        """
        if not self.is_fitted:
            return {'error': 'Model not trained'}

        try:
            # Transform input
            X = self.transform_input(input_dict)

            # Get ensemble prediction
            result = self.predict_with_ensemble(X)

            # Add explanation
            if 'error' not in result:
                explanation = self.get_explanation(X)
                result['explanation'] = explanation

            return result

        except Exception as e:
            return {'error': str(e)}

    def get_feature_importance(self):
        """Get feature importance from the ensemble."""
        if not self.is_fitted or 'Random Forest' not in self.models:
            return None

        rf = self.models['Random Forest']
        importances = rf.feature_importances_

        if not self.feature_columns:
            self.feature_columns = [f"feature_{i}" for i in range(len(importances))]

        importance_list = []
        for i, imp in enumerate(importances):
            importance_list.append({
                'feature': self.feature_columns[i] if i < len(self.feature_columns) else f"feature_{i}",
                'importance': float(imp)
            })

        return sorted(importance_list, key=lambda x: x['importance'], reverse=True)

    def get_model_info(self):
        """Get information about the ensemble models."""
        return {
            'models': list(self.models.keys()),
            'is_fitted': self.is_fitted,
            'threshold': self.threshold,
            'dataset_hash': self.dataset_hash,
        }


def compute_dataset_hash(file_path):
    """Compute hash of dataset for model caching."""
    hasher = hashlib.sha256()
    with open(file_path, 'rb') as f:
        # Read in chunks to handle large files
        for chunk in iter(lambda: f.read(4096), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


# Global instance
_pipeline = None


def get_pipeline():
    """Get global pipeline instance."""
    global _pipeline
    if _pipeline is None:
        _pipeline = EnsembleFraudDetector.get_instance()
    return _pipeline


def reset_pipeline():
    """Reset the pipeline instance."""
    global _pipeline
    _pipeline = None
    EnsembleFraudDetector._instance = None
    EnsembleFraudDetector._initialized = False
    _pipeline = EnsembleFraudDetector.get_instance()
    return _pipeline
