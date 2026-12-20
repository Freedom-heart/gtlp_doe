function I = BMPSave(Nx,patterns,DoeParm,vert)
prefix = DoeParm.prefix;
suffix = DoeParm.suffix;
bmpPath = DoeParm.bmpPath;
try
    delete([bmpPath,prefix,suffix,'.bmp'])
end
% Merge
I = MergeCells(Nx,DoeParm.xSepSize,DoeParm.ySepSize,DoeParm.markerWidth,DoeParm.pixelSize,patterns);
I = uint8(I);
% outer frame
pixelSize = DoeParm.pixelSize;
space = DoeParm.outerFrameSep;
I = padarray(I,round(space/2/pixelSize*[1,1]),0,'both');
if DoeParm.outerFrameWidth>pixelSize/2 || DoeParm.outerFrameSep>pixelSize/2 
    width = DoeParm.outerFrameWidth;
    I = padarray(I,round(width/pixelSize*[1,1]),255,'both');
    I = padarray(I,round(space/pixelSize*[1,1]),0,'both');
end
% add center marker
[~, total_width] = size(I);
% Set the width of the white square block
block_width = 0; % in pixels
% Create a new matrix with the black background
marker = zeros(block_width, total_width);
% Calculate the position of the white square block
block_x_pos = floor((total_width - block_width) / 2) + 1;
block = ones(block_width, block_width) * 255;
% Add the white square block to the matrix
marker(:, block_x_pos:block_x_pos+block_width-1) = block;
I = [marker;I];

I = padarray(I,round(space/2/pixelSize*[1,1]),0,'both');
if vert
    I = I.';
end
imwrite(I, [bmpPath,prefix,suffix,'.bmp'],'bmp');
figure('Position',[0 0 500 402])
imagesc([0 pixelSize*size(I,2)],[0 pixelSize*size(I,1)],I);
colormap(bone)
caxis([0 255])
title({['Eff area: ' num2str(sum(I>0,"all")*pixelSize^2/1e6) ' mm^2'];['Size: ' sprintf('%.1f',size(I,2)*pixelSize),' x ',sprintf('%.1f',size(I,1)*pixelSize), ' um']})
disp(['Saved: ',bmpPath,prefix,suffix,'.bmp'])
% save([bmpPath,prefix,suffix,'.mat'],'patterns')
% disp(['Saved: ',bmpPath,prefix,suffix,'.mat'])
