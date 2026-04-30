"""
AI Explainer Service - Generate explanations for fraud predictions.

Uses rule-based explanations and optionally SHAP values
to explain why a transaction was flagged as suspicious.
"""

import numpy as np


class FraudExplainer:
    """
    Generate human-readable explanations for fraud predictions.

    Combines:
    - Rule-based explanations (fast, deterministic)
    - SHAP-based explanations (when available, more detailed)
    """

    # Feature name mapping for readability
    FEATURE_NAMES = {
        'amount': 'Transaction Amount',
        'time': 'Transaction Time',
        'day_of_week': 'Day of Week',
        'transaction_type': 'Transaction Type',
        'merchant_category': 'Merchant Category',
        'location_risk': 'Location Risk',
        'device_type': 'Device Type',
        'account_age_days': 'Account Age',
        'transaction_frequency': 'Transaction Frequency',
        'avg_transaction_amount': 'Average Transaction Amount',
        'distance_from_home': 'Distance from Home',
        'is_foreign_transaction': 'Foreign Transaction',
        'is_night_transaction': 'Night Transaction',
    }

    # Explanation templates
    EXPLANATION_TEMPLATES = {
        'high_amount': {
            'condition': lambda tx: tx.get('amount', 0) > 500,
            'reason': 'Unusually high transaction amount (${amount})',
            'severity': 'high',
        },
        'very_high_amount': {
            'condition': lambda tx: tx.get('amount', 0) > 1000,
            'reason': 'Very high transaction amount (${amount}) - significantly above average',
            'severity': 'critical',
        },
        'foreign_transaction': {
            'condition': lambda tx: tx.get('is_foreign_transaction', 0) == 1 or tx.get('is_foreign', False),
            'reason': 'Foreign transaction from unusual country ({country})',
            'severity': 'high',
        },
        'night_transaction': {
            'condition': lambda tx: tx.get('is_night_transaction', 0) == 1 or tx.get('is_night', False),
            'reason': 'Transaction at unusual time (night)',
            'severity': 'medium',
        },
        'high_distance': {
            'condition': lambda tx: tx.get('distance_from_home', 0) > 100,
            'reason': 'Transaction far from usual location ({distance} km from home)',
            'severity': 'medium',
        },
        'new_device': {
            'condition': lambda tx: tx.get('device_type', '') in ['tablet', 'ATM'],
            'reason': 'Unusual device type ({device_type})',
            'severity': 'low',
        },
        'high_location_risk': {
            'condition': lambda tx: tx.get('location_risk', '') == 'high',
            'reason': 'High-risk location',
            'severity': 'high',
        },
        'amount_vs_avg': {
            'condition': lambda tx: tx.get('amount', 0) > tx.get('avg_transaction_amount', 0) * 3,
            'reason': 'Amount ({amount}) much higher than average ({avg_amount})',
            'severity': 'high',
        },
    }

    def explain(self, transaction_data, probability=None, model_explanations=None):
        """
        Generate explanation for a flagged transaction.

        Args:
            transaction_data: Dictionary with transaction features
            probability: Fraud probability from the model
            model_explanations: Feature importance from the model

        Returns:
            Dictionary with explanation details
        """
        explanations = []

        # Rule-based explanations
        for rule_name, rule in self.EXPLANATION_TEMPLATES.items():
            try:
                if rule['condition'](transaction_data):
                    reason = rule['reason'].format(**{
                        k: transaction_data.get(k, 'N/A')
                        for k in ['amount', 'country', 'distance', 'device_type', 'avg_amount']
                    })
                    explanations.append({
                        'rule': rule_name,
                        'reason': reason,
                        'severity': rule['severity'],
                        'feature': self._get_feature_for_rule(rule_name),
                    })
            except (KeyError, TypeError):
                continue

        # Sort by severity
        severity_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
        explanations.sort(key=lambda x: severity_order.get(x['severity'], 3))

        # Add model-based explanations if available
        if model_explanations:
            for exp in model_explanations[:3]:
                feature_name = self.FEATURE_NAMES.get(
                    exp.get('feature', ''), exp.get('feature', '')
                )
                explanations.append({
                    'rule': 'model',
                    'reason': f'{feature_name} contributed to risk score',
                    'severity': 'medium',
                    'feature': exp.get('feature', ''),
                    'importance': exp.get('importance', 0),
                })

        # Generate summary
        summary = self._generate_summary(explanations, probability)

        return {
            'summary': summary,
            'explanations': explanations[:5],
            'risk_factors': len([e for e in explanations if e['severity'] in ('high', 'critical')]),
            'total_factors': len(explanations),
        }

    def _get_feature_for_rule(self, rule_name):
        """Map rule name to feature name."""
        mapping = {
            'high_amount': 'amount',
            'very_high_amount': 'amount',
            'foreign_transaction': 'is_foreign_transaction',
            'night_transaction': 'is_night_transaction',
            'high_distance': 'distance_from_home',
            'new_device': 'device_type',
            'high_location_risk': 'location_risk',
            'amount_vs_avg': 'amount',
        }
        return mapping.get(rule_name, '')

    def _generate_summary(self, explanations, probability):
        """Generate a human-readable summary."""
        if not explanations:
            if probability and probability > 0.5:
                return 'Model detected suspicious patterns'
            return 'No significant risk factors identified'

        high_risk = [e for e in explanations if e['severity'] in ('high', 'critical')]
        reasons = [e['reason'] for e in high_risk[:2]]

        if len(reasons) == 0:
            return 'Minor risk indicators detected'
        elif len(reasons) == 1:
            return f'Flagged: {reasons[0]}'
        else:
            return f'Flagged: {reasons[0]} and {reasons[1]}'


# Singleton instance
_explainer = None


def get_explainer():
    """Get global explainer instance."""
    global _explainer
    if _explainer is None:
        _explainer = FraudExplainer()
    return _explainer