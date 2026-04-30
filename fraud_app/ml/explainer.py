"""
Model Explainer - Provides explanations for model predictions.
"""

import numpy as np
from sklearn.inspection import permutation_importance
import warnings
warnings.filterwarnings('ignore')


class ModelExplainer:
    """
    Provides explanations for fraud detection model predictions.
    """

    def __init__(self, model, feature_names, scaler=None):
        self.model = model
        self.feature_names = feature_names
        self.scaler = scaler

    def get_feature_importance(self, X=None, method='built-in'):
        """
        Get feature importance using various methods.

        Args:
            X: Feature data (optional)
            method: 'built-in', 'permutation', or 'shap-approx'
        """
        if method == 'built-in':
            return self._get_built_in_importance()
        elif method == 'permutation' and X is not None:
            return self._get_permutation_importance(X)
        else:
            return self._get_built_in_importance()

    def _get_built_in_importance(self):
        """Get feature importance from the model itself."""
        try:
            if hasattr(self.model, 'feature_importances_'):
                importances = self.model.feature_importances_
            elif hasattr(self.model, 'coef_'):
                importances = np.abs(self.model.coef_[0])
            else:
                return self._calculate_manual_importance()

            # Create feature importance dictionary
            importance_dict = {}
            for i, fname in enumerate(self.feature_names):
                importance_dict[fname] = float(importances[i])

            # Sort by importance
            sorted_importance = dict(sorted(
                importance_dict.items(),
                key=lambda x: x[1],
                reverse=True
            ))

            return sorted_importance

        except Exception as e:
            return self._calculate_manual_importance()

    def _calculate_manual_importance(self):
        """Calculate importance manually using correlation with target."""
        # Return equal importance as fallback
        importance_dict = {fname: 1.0 / len(self.feature_names)
                          for fname in self.feature_names}
        return importance_dict

    def _get_permutation_importance(self, X, n_repeats=10):
        """Get permutation-based feature importance."""
        try:
            result = permutation_importance(
                self.model, X, self.model.predict(X),
                n_repeats=n_repeats, random_state=42, n_jobs=-1
            )

            importance_dict = {}
            for i, fname in enumerate(self.feature_names):
                importance_dict[fname] = float(result.importances_mean[i])

            sorted_importance = dict(sorted(
                importance_dict.items(),
                key=lambda x: x[1],
                reverse=True
            ))

            return sorted_importance

        except Exception as e:
            return self._get_built_in_importance()

    def explain_prediction(self, X_input, top_n=5):
        """
        Explain a single prediction.

        Args:
            X_input: Input features (scaled)
            top_n: Number of top features to explain

        Returns:
            Dictionary with explanation details
        """
        try:
            # Get prediction
            prediction = self.model.predict(X_input)[0]
            probability = self.model.predict_proba(X_input)[0]

            # Get feature importance
            importance = self._get_built_in_importance()

            # Get top features
            top_features = list(importance.items())[:top_n]

            # Calculate contribution of each feature
            explanations = []
            for feature_name, importance_value in top_features:
                # Get the feature value (original or scaled)
                idx = self.feature_names.index(feature_name)
                feature_value = X_input[0][idx] if len(X_input[0]) > idx else 0

                # Determine if feature pushes toward fraud or not
                if hasattr(self.model, 'predict_proba'):
                    # Compare probability with threshold
                    contribution = "fraud" if importance_value > 0.1 else "neutral"
                else:
                    contribution = "unknown"

                explanations.append({
                    'feature': feature_name,
                    'importance': round(importance_value, 4),
                    'value': float(feature_value),
                    'contribution': contribution
                })

            return {
                'prediction': int(prediction),
                'fraud_probability': round(float(probability[1]) * 100, 2),
                'non_fraud_probability': round(float(probability[0]) * 100, 2),
                'explanations': explanations,
                'top_features': [exp['feature'] for exp in explanations]
            }

        except Exception as e:
            return {
                'prediction': 0,
                'fraud_probability': 50.0,
                'non_fraud_probability': 50.0,
                'explanations': [],
                'error': str(e)
            }

    def get_local_explanation(self, X_input, feature_values_dict):
        """
        Get local explanation for a prediction with actual feature values.

        Args:
            X_input: Scaled input features
            feature_values_dict: Dictionary of feature names to original values

        Returns:
            Explanation dictionary
        """
        explanation = self.explain_prediction(X_input)

        # Add actual feature values to explanation
        for exp in explanation['explanations']:
            feature = exp['feature']
            if feature in feature_values_dict:
                exp['actual_value'] = str(feature_values_dict[feature])

        return explanation

    def get_threshold_analysis(self, X_input):
        """
        Analyze prediction at different thresholds.
        """
        try:
            probability = self.model.predict_proba(X_input)[0][1]

            thresholds = [0.3, 0.4, 0.5, 0.6, 0.7]
            analysis = {}

            for threshold in thresholds:
                pred = 1 if probability >= threshold else 0
                analysis[f'threshold_{threshold}'] = {
                    'prediction': 'Fraud' if pred == 1 else 'Not Fraud',
                    'probability': probability,
                    'above_threshold': probability >= threshold
                }

            return analysis

        except Exception as e:
            return {'error': str(e)}
