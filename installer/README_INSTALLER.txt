Instalador Windows
==================

Requisitos:
- Windows 10/11.
- Inno Setup 6 instalado.
- Haber generado antes la carpeta dist/FastSamplerDownloaderEditor_Portable.

Pasos:
1. Desde la raiz del proyecto, ejecuta:
   powershell -ExecutionPolicy Bypass -File .\build_portable.ps1

2. Abre installer/DescargadorLocal.iss con Inno Setup.

3. Pulsa Compile.

4. El instalador se genera en:
   installer_output/FastSamplerDownloaderEditor_Setup_v0.6.14.0-rc1.exe

Nota:
Para publicar, sube el instalador a GitHub Releases. No lo metas como archivo normal del repositorio.
