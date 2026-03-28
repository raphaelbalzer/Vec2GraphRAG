## Quickstart Guide

1. Navigate into the sys-src folder
2. run `docker compose up --build -d`
3. Wait until the model is completely downloaded. For this you can inspect the logs of the model downloader container with: `docker logs -f bdt_model_loader`
4. Open the streamlit webinterface on `http://127.0.0.1:8501/`

**Note:** The first response will take longer, because the model needs to be loaded into the GPU Memory/Ram.

## License
The source code of this project is licensed under the MIT License. The technical report and documentation are licensed under Creative Commons Attribution 4.0 International (CC BY 4.0).


