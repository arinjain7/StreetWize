import pickle
import numpy as np
from sklearn.linear_model import LogisticRegression

X = np.array([
    [1, 1, 50],
    [3, 2, 40],
    [6, 3, 10],
    [10, 3, 5]
])

y = [0, 0, 1, 1]

model = LogisticRegression()
model.fit(X, y)

pickle.dump(model, open("backend/risk_model.pkl", "wb"))
