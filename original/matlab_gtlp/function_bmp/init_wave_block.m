function DoeParm = init_wave_block()
DoeParm.prefix = '0121';
DoeParm.suffix = '_3_wave_75';
% system param.
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;
% size
DoeParm.xCellSize = 60; % in um
DoeParm.xSepSize = 20; % in um
DoeParm.yCellSize = 50; % in um
DoeParm.ySepSize = 25;
% marker
DoeParm.outerFrameWidth = 0;
DoeParm.outerFrameSep = 10;
DoeParm.markerWidth = 0;
DoeParm.fontSize = 15;
% path
DoeParm.bmpPath = '.\BMP\';
DoeParm.calPath = '\\tower\optics\Projects\DLW-proj\Analysis\';
DoeParm.lpFile = 'lp_fit_files\lp0110-145-70.mat';
DoeParm.gtFile = 'gt_fit_files\gt0120-145-75.mat';
end