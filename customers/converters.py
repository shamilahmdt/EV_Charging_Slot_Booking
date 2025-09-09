# customers/converters.py
class FloatConverter:
    regex = r'-?\d+\.?\d*'  # Matches positive/negative floats (e.g., 12.34, -12.34, 12)

    def to_python(self, value):
        return float(value)  # Convert string to float

    def to_url(self, value):
        return str(value)  # Convert float back to string for URL