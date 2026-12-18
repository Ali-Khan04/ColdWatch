# ColdWatch Leave-One-Image-Out Validation

## Dataset construction
- Baseline configuration: Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB.
- Historical baseline executions with any reported Init Duration were excluded.
- Repeated eligible workflow executions were aggregated to one median target per image.
- Images evaluated: 37.
- Total eligible executions: 74.
- Image features: log file size, log pixel count, aspect ratio, and image format.
- Validation: leave one entire image out; fit preprocessing and regression only on the remaining images.

## Results
                   model  n_images     MAE_ms    RMSE_ms  MAPE_percent        R2  mean_actual_ms  mean_predicted_ms
  training_mean_baseline        37 113.390390 128.444434      9.574360 -0.056327     1190.851351        1190.851351
training_median_baseline        37 111.000000 128.888465      9.199773 -0.063643     1190.851351        1168.445946
    ridge_image_features        37  61.794286  72.800367      5.325111  0.660660     1190.851351        1189.691172

## Interpretation
The training-mean and training-median baselines predict each held-out image using only aggregate workflow durations from the other training images. The ridge feature model uses image metadata to estimate workflow duration for an image excluded entirely from training.

Compare both models. If the feature model does not improve over the median baseline, the current dataset does not support a reliable image-feature-based predictor. Do not describe the model as generalizing successfully merely because its error is low; consider the number of images and compare it with the baseline.

## Limitations
- Validation is limited to the measured 37-image dataset and baseline memory configuration.
- Images with missing manifest metadata are not silently imputed.
- This is image-level validation, not validation on a separate independently collected dataset.
- Initialization-reported executions are excluded from this ordinary-duration model and will be analyzed separately.
