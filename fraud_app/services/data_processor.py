"""
Data Processor Service - Handles all data preprocessing tasks.

Features:
- SMOTE oversampling for class imbalance
- class_weight='balanced' support
- Comprehensive preprocessing pipeline
"""

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, LabelEncoder
import warnings
warnings.filterwarnings('ignore')

# Try to import imblearn for SMOTE, fallback to class_weight if not available
try:
    from imblearn.over_sampling import SMOTE
    HAS_SMOTE = True
except ImportError:
    HAS_SMOTE = False

# Maximum sample size for training (None = use full dataset)
# Set to a number (e.g., 50000) to limit sample size for performance
MAX_SAMPLE_SIZE = None


class DataProcessor:
    """
    Handles data loading, preprocessing, and splitting for fraud detection.
    """

    def __init__(self):
        self.df = None
        self.scaler = StandardScaler()
        self.label_encoders = {}
        self.feature_columns = []
        self.target_column = 'is_fraud'
        self.X_train = None
        self.X_test = None
        self.y_train = None
        self.y_test = None
        self.is_fraud_column = 'is_fraud'

    def load_data(self, file_path):
        """Load data from CSV file."""
        try:
            self.df = pd.read_csv(file_path)

            # Apply configurable sample size limit
            global MAX_SAMPLE_SIZE
            if MAX_SAMPLE_SIZE is not None and len(self.df) > MAX_SAMPLE_SIZE:
                self.df = self.df.sample(n=MAX_SAMPLE_SIZE, random_state=42)

            return True, "Data loaded successfully"
        except Exception as e:
            return False, f"Error loading data: {str(e)}"

    def generate_sample_data(self, n_samples=None):
        """Generate sample fraud detection dataset for testing."""
        np.random.seed(42)

        # Use a large default if n_samples not specified
        if n_samples is None:
            n_samples = 50000  # Generate 50k samples by default

        # Generate features
        data = {
            'transaction_id': range(1, n_samples + 1),
            'amount': np.random.exponential(scale=100, size=n_samples),
            'time': np.random.randint(0, 24, n_samples),
            'day_of_week': np.random.randint(0, 7, n_samples),
            'transaction_type': np.random.choice(['purchase', 'transfer', 'withdrawal', 'payment'], n_samples),
            'merchant_category': np.random.choice(['retail', 'online', 'restaurant', 'travel', 'groceries'], n_samples),
            'location_risk': np.random.choice(['low', 'medium', 'high'], n_samples, p=[0.6, 0.3, 0.1]),
            'device_type': np.random.choice(['mobile', 'desktop', 'tablet'], n_samples),
            'account_age_days': np.random.randint(1, 2000, n_samples),
            'transaction_frequency': np.random.randint(1, 50, n_samples),
            'avg_transaction_amount': np.random.exponential(scale=100, size=n_samples),
            'distance_from_home': np.random.exponential(scale=50, size=n_samples),
            'is_foreign_transaction': np.random.choice([0, 1], n_samples, p=[0.85, 0.15]),
            'is_night_transaction': np.random.choice([0, 1], n_samples, p=[0.7, 0.3]),
        }

        self.df = pd.DataFrame(data)

        # Generate fraud labels based on rules
        fraud_prob = np.zeros(n_samples)

        # High amount increases fraud probability
        fraud_prob += (self.df['amount'] > 300).astype(float) * 0.3

        # High location risk increases fraud probability
        fraud_prob += (self.df['location_risk'] == 'high').astype(float) * 0.4
        fraud_prob += (self.df['location_risk'] == 'medium').astype(float) * 0.2

        # Foreign transactions more likely fraud
        fraud_prob += self.df['is_foreign_transaction'] * 0.25

        # Night transactions more likely fraud
        fraud_prob += self.df['is_night_transaction'] * 0.15

        # High distance from home increases fraud
        fraud_prob += (self.df['distance_from_home'] > 100).astype(float) * 0.2

        # Normalize and create labels
        fraud_prob = np.clip(fraud_prob, 0, 1)
        self.df['is_fraud'] = (np.random.random(n_samples) < fraud_prob).astype(int)

        # Add some random fraud for variety
        self.df['is_fraud'] = np.random.choice([0, 1], n_samples, p=[0.92, 0.08])

        self.feature_columns = [col for col in self.df.columns if col not in ['transaction_id', 'is_fraud']]

        return True, "Sample data generated successfully"

    def get_dataset_statistics(self):
        """Calculate and return dataset statistics."""
        if self.df is None:
            return None

        # Identify target column for fraud
        if 'is_fraud' in self.df.columns:
            fraud_col = 'is_fraud'
        elif 'Class' in self.df.columns:
            fraud_col = 'Class'
        else:
            return None

        total = len(self.df)
        frauds = self.df[fraud_col].sum()
        non_frauds = total - frauds
        fraud_percentage = (frauds / total) * 100

        stats = {
            'total_transactions': total,
            'total_frauds': int(frauds),
            'total_non_frauds': int(non_frauds),
            'fraud_percentage': round(fraud_percentage, 2),
            'non_fraud_percentage': round(100 - fraud_percentage, 2),
        }

        return stats

    def get_column_info(self):
        """Get information about columns in the dataset."""
        if self.df is None:
            return None

        columns_info = []
        for col in self.df.columns:
            columns_info.append({
                'name': col,
                'dtype': str(self.df[col].dtype),
                'null_count': int(self.df[col].isnull().sum()),
                'unique_count': int(self.df[col].nunique()),
                'sample_values': self.df[col].head(5).tolist()
            })

        return columns_info

    def preprocess_data(self, handle_imbalance='class_weight', scale_features=True):
        """
        Preprocess the data:
        - Handle missing values
        - Encode categorical variables
        - Handle class imbalance
        - Scale features
        """
        if self.df is None:
            return False, "No data loaded"

        try:
            # Make a copy
            df_processed = self.df.copy()

            # Identify target column
            if 'is_fraud' in df_processed.columns:
                target = 'is_fraud'
            elif 'Class' in df_processed.columns:
                target = 'Class'
            elif 'fraud' in df_processed.columns:
                target = 'fraud'
            else:
                return False, "Target column 'is_fraud' or 'Class' not found"

            # Identify feature columns (exclude ID and target)
            self.feature_columns = [col for col in df_processed.columns
                                   if col.lower() not in ['transaction_id', 'id', 'is_fraud', 'fraud', 'class']]

            # Handle missing values
            for col in self.feature_columns:
                if df_processed[col].dtype == 'object':
                    df_processed[col].fillna(df_processed[col].mode()[0] if len(df_processed[col].mode()) > 0 else 'unknown', inplace=True)
                else:
                    df_processed[col].fillna(df_processed[col].median(), inplace=True)

            # Encode categorical variables
            for col in self.feature_columns:
                if df_processed[col].dtype == 'object':
                    if col not in self.label_encoders:
                        le = LabelEncoder()
                        df_processed[col] = le.fit_transform(df_processed[col].astype(str))
                        self.label_encoders[col] = le
                    else:
                        le = self.label_encoders[col]
                        # Handle unseen labels
                        known_labels = set(le.classes_)
                        df_processed[col] = df_processed[col].apply(
                            lambda x: x if x in known_labels else le.classes_[0]
                        )
                        df_processed[col] = le.transform(df_processed[col].astype(str))

            # Extract features and target
            X = df_processed[self.feature_columns]
            y = df_processed[target].astype(int)
            # X = df_processed[self.feature_columns]
            # y = df_processed[target]

            # Split data
            self.X_train, self.X_test, self.y_train, self.y_test = train_test_split(
                X, y, test_size=0.2, random_state=42, stratify=y
            )

            # Handle class imbalance
            if handle_imbalance == 'smote' and HAS_SMOTE:
                smote = SMOTE(random_state=42)
                self.X_train, self.y_train = smote.fit_resample(self.X_train, self.y_train)
            elif handle_imbalance == 'smote' and not HAS_SMOTE:
                # Fallback to class_weight if imblearn not available
                handle_imbalance = 'class_weight'
            # If class_weight, we'll handle it in the model training

            # Scale features
            if scale_features:
                self.X_train = self.scaler.fit_transform(self.X_train)
                self.X_test = self.scaler.transform(self.X_test)

            self.handle_imbalance_method = handle_imbalance

            return True, "Data preprocessed successfully"

        except Exception as e:
            return False, f"Error preprocessing data: {str(e)}"

    def get_preprocessed_data(self):
        """Return preprocessed data for training."""
        return self.X_train, self.X_test, self.y_train, self.y_test

    def get_feature_names(self):
        """Return feature column names."""
        return self.feature_columns

    def get_scaler(self):
        """Return the scaler object."""
        return self.scaler

    def get_label_encoders(self):
        """Return label encoders."""
        return self.label_encoders

    def transform_input_data(self, input_dict):
        """
        Transform user input for prediction.
        """
        try:
            df_input = pd.DataFrame([input_dict])

            # Encode categorical variables using saved encoders
            for col in self.feature_columns:
                if col in df_input.columns:
                    if col in self.label_encoders:
                        le = self.label_encoders[col]
                        if df_input[col].iloc[0] in le.classes_:
                            df_input[col] = le.transform(df_input[col].astype(str))
                        else:
                            df_input[col] = 0
                    # For numeric columns, keep as is

            # Ensure all feature columns exist
            for col in self.feature_columns:
                if col not in df_input.columns:
                    df_input[col] = 0

            # Scale the input
            X = df_input[self.feature_columns]
            X_scaled = self.scaler.transform(X)

            return X_scaled

        except Exception as e:
            raise ValueError(f"Error transforming input: {str(e)}")
