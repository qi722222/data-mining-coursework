"""Explain the Hong Kong k=3 weighting comparison with two controlled split tests."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from kmeans_baseline import features, fit_kmeans, load_listings, order_labels
from market_checks import BLOCKS, K, align_to_reference


def run(paths, output):
    concentration, split_gains, transitions, profiles = [], [], [], []
    for path in paths:
        frame = load_listings(path)
        matrix = features(frame, BLOCKS)
        account_size = frame["host_id"].map(frame["host_id"].value_counts()).to_numpy()
        listing_weights = np.full(len(frame), 1 / len(frame))
        account_weights = 1 / account_size
        account_weights /= account_weights.sum()

        listing_clusters = order_labels(fit_kmeans(matrix, K).labels_)
        account_clusters = align_to_reference(
            listing_clusters, fit_kmeans(matrix, K, weights=1 / account_size).labels_
        )
        flow = pd.crosstab(listing_clusters, account_clusters).rename_axis("listing_cluster").reset_index()
        transitions.append(flow.assign(source=path.name))

        for name, labels in [("By listing", listing_clusters), ("By account", account_clusters)]:
            for cluster, group in frame.assign(cluster=labels).groupby("cluster"):
                room_mix = group["room_type"].value_counts(normalize=True)
                profiles.append({
                    "source": path.name, "weighting": name, "cluster": cluster,
                    "listings": len(group), "dominant_room_type": room_mix.index[0],
                    "dominant_room_type_pct": 100 * room_mix.iloc[0],
                    "median_minimum_nights": group["minimum_nights"].median(),
                    "median_guest_capacity": group["accommodates"].median(),
                })

        for cluster, group in frame.assign(cluster=listing_clusters).groupby("cluster"):
            counts = group["host_id"].value_counts()
            concentration.append({
                "source": path.name, "listing_cluster": cluster,
                "listings": len(group), "accounts": len(counts),
                "top_10_share_of_cluster_pct": 100 * counts.head(10).sum() / len(group),
                "share_of_listing_weight_pct": 100 * listing_weights[group.index].sum(),
                "share_of_account_weight_pct": 100 * account_weights[group.index].sum(),
                "median_minimum_nights": group["minimum_nights"].median(),
            })

        for name, weights in [("By listing", listing_weights), ("By account", account_weights)]:
            for room_type in ("Private room", "Entire home/apt"):
                selected = frame["room_type"].eq(room_type).to_numpy()
                one, two = [
                    fit_kmeans(matrix[selected], centers, weights=weights[selected]).inertia_
                    for centers in (1, 2)
                ]
                split_gains.append({
                    "source": path.name, "weighting": name, "room_type": room_type,
                    "one_center_error": one, "two_center_error": two, "error_reduction": one - two,
                })

    output.mkdir(parents=True, exist_ok=True)
    for filename, rows in [("cluster_concentration", concentration), ("split_gain", split_gains),
                           ("cluster_profiles", profiles)]:
        pd.DataFrame(rows).to_csv(output / f"{filename}.csv", index=False, float_format="%.6f")
    pd.concat(transitions, ignore_index=True).to_csv(output / "cluster_flows.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings", nargs="+", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=2):
        run(args.listings, args.output)
