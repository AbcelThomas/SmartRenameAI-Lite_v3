import pandas as pd
from sklearn.cluster import KMeans
import matplotlib.pyplot as plt

def cluster_customers(data, clusters=3):
    model = KMeans(n_clusters=clusters, random_state=42)
    labels = model.fit_predict(data)
    plt.scatter(data.iloc[:, 0], data.iloc[:, 1], c=labels)
    plt.title("Customer Segmentation")
    plt.show()
    return labels
