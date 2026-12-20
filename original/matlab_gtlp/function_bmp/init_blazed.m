function DoeParm = init_blazed()
DoeParm.prefix = '0125';
DoeParm.suffix = '_blz_inv_65';
% system param.
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;

% Blazed DOE param.
% 角度/周期只能选一个定义
% DoeParm.theta = 15;
DoeParm.period = 6;
DoeParm.lambda = 1.55; % 波长（um）
DoeParm.n = 1.6;
DoeParm.runTimes = 500;
% size
DoeParm.xCellSize = 1500; % in um
DoeParm.xSepSize = 1500; % in um
DoeParm.yCellSize = 1500; % in um
DoeParm.ySepSize = 1500;
% marker
DoeParm.markerWidth = 0;
DoeParm.outerFrameWidth = 0;
DoeParm.outerFrameSep = 40;
DoeParm.fontSize = 80;
% path
DoeParm.bmpPath = '.\BMP\';
DoeParm.calPath = '\\tower\optics\Projects\DLW-proj\Analysis\';
DoeParm.lpFile = 'lp_fit_files\lp0125-150-65.mat';
DoeParm.gtFile = 'gt_fit_files\gt0125-150-65.mat';
end