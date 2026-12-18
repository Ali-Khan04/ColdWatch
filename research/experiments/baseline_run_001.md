# ColdWatch - Workflow 1 Baseline Run 001

## Workflow

Sequential Image Processing

## AWS Configuration

- Region: us-east-1
- Workflow type: Step Functions Standard
- Lambda runtime: Python 3.13
- Input image: incoming/cloud-watch.jpeg

## Execution Result

- Status: SUCCEEDED
- Execution duration: 5.130 seconds
- Execution history events: 22

## Individual Lambda Durations

| Lambda         | Duration (seconds) |
| -------------- | -----------------: |
| ValidateImage  |              0.897 |
| ResizeImage    |              1.757 |
| WatermarkImage |              1.388 |
| StoreImage     |              0.763 |

## Total Lambda Task Duration

4.805 seconds

## Observations

- All four Lambda functions executed successfully.
- Functions executed sequentially.
- Image was resized and watermarked.
- Final image was verified in S3.
- Workflow duration includes orchestration overhead.
- Single execution; not suitable for statistical conclusions.

## Final Output

- Stored: true
- Bucket: serverless-research-cloud-lab-project
- Object key: processed/watermarked/cloud-watch.jpeg
- Content type: image/jpeg
- Final size: 91,718 bytes
- Output truncated: false
