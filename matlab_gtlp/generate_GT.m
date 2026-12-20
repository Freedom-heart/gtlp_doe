function I_gt =generate_GT(N,DoeParm_gt)
% % DOE graytable blocks
dose_list = flip(floor(linspace(0,255,N)));
dose_list = [255,dose_list,255];
N = N+2;
% 生成子图案，存入元胞数组spl_list
spl_list = cell(1,length(dose_list));
for ii=1:length(dose_list)
    I = Stitch2D(dose_list(ii),DoeParm_gt);
    spl_list{ii} = I;
end
% 合并子图案
I_gt = MergeCells(N,DoeParm_gt.xSepSize,DoeParm_gt.ySepSize,DoeParm_gt.markerWidth,DoeParm_gt.pixelSize,spl_list);
I_gt = uint8(I_gt);