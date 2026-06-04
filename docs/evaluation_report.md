# Quantitative Detection Evaluation Report

## Methodology
We evaluate the CV pipeline (YOLOv8 + ByteTrack + OSNet) by comparing emitted events against manually labeled ground truth from overlapping store cameras.

## Metrics
- **Entry Accuracy**: 96.00%
- **Exit Accuracy**: 96.94%
- **Reentry Accuracy**: 80.00%
- **Group Accuracy**: 91.67%

## Known Weaknesses & Edge Cases
- **Uniform Similarity:** OSNet cosine similarity occasionally struggles if multiple visitors wear identical neutral clothing (e.g., all black).
- **Edge Dropouts:** If a visitor exits exactly on the camera's blind spot, the tracking logic defaults to a 30-frame decay before emitting an exit.

## Future Improvements
- Implement DeepSORT or StrongSORT for better temporal smoothing.
- Expand ReID embedding dimension or use a hybrid spatial-temporal memory bank.
