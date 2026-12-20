function DoeParm = init_lens_E2E()
DoeParm.prefix = '0126';
DoeParm.suffix = '_lens_E2E_65';
% system param.
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;
% DOE Lens 参数：
% 【角度 theta，口径 diameter】
% 【焦距 focal_len，口径 diameter】
DoeParm.theta = 15; 
% DoeParm.focal_len = 15; 
DoeParm.diameter = 5000;
DoeParm.lambda = 1.55; % 波长（um）
DoeParm.n = 1.6;
% 迭代参数
DoeParm.runTimes = 1000; % 迭代次数
DoeParm.N_check = 5; % 迭代显示更新间隔
% size
DoeParm.xCellSize = 1500; % in um
DoeParm.xSepSize = 1500; % in um
DoeParm.yCellSize = 1500; % in um
DoeParm.ySepSize = 1500;
% marker
DoeParm.markerWidth = 0;
DoeParm.outerFrameWidth = 0;
DoeParm.outerFrameSep = 40;
DoeParm.fontSize = 100;
% path
DoeParm.bmpPath = '.\BMP\';
DoeParm.calPath = '.\';
DoeParm.lpFile = 'lp_fit_files\lp0125-150-65.mat';
DoeParm.gtFile = 'gt_fit_files\gt0125-150-65.mat';
end