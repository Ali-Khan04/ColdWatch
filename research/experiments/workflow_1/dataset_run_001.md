
# ColdWatch - Dataset Experiment 001

## Input
- Image: jpg_001.jpg
- S3 key: dataset/jpg/jpg_001.jpg
- Format: JPEG
- Dimensions: 1920 x 1080
- Input size: 317.83 KB

## AWS Configuration
- Region: us-east-1
- Workflow: coldwatch-image-processing-workflow
- Type: Step Functions Standard
- Lambda runtime: Python 3.13

## Execution
- Status: SUCCEEDED
- Overall duration: 3.330 seconds
- Event history: 22 events

## State Timeline
| State | Started After (s) | Completed After (s) |
|---|---:|---:|
| ValidateImage | 0.029 | 0.280 |
| ResizeImage | 0.280 | 1.045 |
| WatermarkImage | 1.045 | 2.431 |
| StoreImage | 2.431 | 3.292 |

## Final Output
- Stored: true
- Key: processed/watermarked/jpg_001.jpg
- Content type: image/jpeg
- Size: 65,694 bytes

## Notes
- All four Lambda states succeeded.
- Image was successfully processed and stored.
- This is a single execution, not a statistical benchmark.
- State timeline durations are not equivalent to Lambda billed durations.


## Cold Start Investigation

### ValidateImage - CloudWatch Evidence

| Invocation | Result | Duration | Billed Duration | Init Duration |
|---|---|---:|---:|---:|
| 1 | Failed (403) | 193.03 ms | 698 ms | 504.35 ms |
| 2 | Succeeded | 131.65 ms | 132 ms | Not reported |
| 3 | Succeeded | 122.20 ms | 123 ms | Not reported |

### Observations

- The first invocation initialized a new Lambda execution environment.
- The first invocation failed because of S3 permissions.
- The following two invocations showed no initialization duration.
- The successful Dataset Run 001 execution reused an existing execution environment, based on the available logs.
- Failed invocations can still initialize Lambda execution environments.

### Cold Start Classification

- ValidateImage: Warm during Dataset Run 001.
- Evidence: No new INIT_START or Init Duration reported for its successful invocation.
- Classification confidence: Supported by available CloudWatch logs.
