#!/bin/bash
#SBATCH -J tmf-mirror
#SBATCH -p compute
#SBATCH -a 0-37%12
#SBATCH -c 4
#SBATCH --mem=16G
#SBATCH -t 04:00:00
#SBATCH -o /scratch/biodiversity-dt/viz/tmf_mirror/logs/%a.out
# Reproject JRC TMF v1_2025 onto the web-mercator tile grid (nearest, as the WMS draws it) for the
# viewer's fallback copy: the whole study area at z9 (AnnualChange) or z10 (year layers), and the
# tour's three areas at z12. Tasks 0-35: AnnualChange 1990-2025; 36/37: Deforestation/DegradationYear.
set -euo pipefail
module load gdal/3.9.0
D=/scratch/biodiversity-dt/data/tmf; O=/scratch/biodiversity-dt/viz/tmf_mirror/warp
i=$SLURM_ARRAY_TASK_ID
if [ $i -lt 36 ]; then L=AnnualChange_$((1990+i)); SRC=$D/AnnualChange/$L.vrt; OT=Byte; FULL="0 -1174072.754460 4461476.466949 1174072.754460 305.748113"
elif [ $i -eq 36 ]; then L=DeforestationYear; SRC=$D/$L.vrt; OT=UInt16; FULL="0 -1134936.995978 4461476.466949 1134936.995978 152.874057"
else L=DegradationYear; SRC=$D/$L.vrt; OT=UInt16; FULL="0 -1134936.995978 4461476.466949 1134936.995978 152.874057"; fi
warp(){ # area xmin ymin xmax ymax res
  out=$O/${L}_$1.tif; [ -s $out ] && return 0
  gdalwarp -q -overwrite -t_srs EPSG:3857 -te $2 $3 $4 $5 -tr $6 $6 -r near -ot $OT \
    -srcnodata 0 -dstnodata 0 -wo NUM_THREADS=4 -multi -wm 2048 \
    -co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=IF_SAFER $SRC $out.tmp.tif && mv $out.tmp.tif $out
}
warp full $FULL
warp bats    1516510.641178 -29351.818862 1643701.856244 68487.577344 38.218514
warp maiko   2690583.395638 -19567.879241 2896046.127669 156543.033928 38.218514
warp salonga 2142682.776890 -391357.584820 2534040.361710 -97839.396205 38.218514
echo done $L
