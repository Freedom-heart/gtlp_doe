function I = BMPSave_angle(Nx, patterns, DoeParm, angle)
    % 参数说明：
    % Nx - 合并单元的数量
    % patterns - 生成的图案集合
    % DoeParm - 参数结构体，包含多个参数设置
    % angle - 旋转角度（例如，0, 45, 90）

    prefix = DoeParm.prefix;
    suffix = DoeParm.suffix;
    bmpPath = DoeParm.bmpPath;
    try
        delete([bmpPath, prefix, suffix, '.bmp'])
    end
    % 合并图案
    I = MergeCells(Nx, DoeParm.xSepSize, DoeParm.ySepSize, DoeParm.markerWidth, DoeParm.pixelSize, patterns);
    I = uint8(I);
    % 外框
    pixelSize = DoeParm.pixelSize;
    space = DoeParm.outerFrameSep;
    I = padarray(I, round(space/2/pixelSize * [1, 1]), 0, 'both');
    if DoeParm.outerFrameWidth > pixelSize/2 || DoeParm.outerFrameSep > pixelSize/2 
        width = DoeParm.outerFrameWidth;
        I = padarray(I, round(width/pixelSize * [1, 1]), 255, 'both');
        I = padarray(I, round(space/pixelSize * [1, 1]), 0, 'both');
    end
    % 添加中心标记
    [~, total_width] = size(I);
    block_width = 0; % in pixels
    marker = zeros(block_width, total_width);
    block_x_pos = floor((total_width - block_width) / 2) + 1;
    block = ones(block_width, block_width) * 255;
    marker(:, block_x_pos:block_x_pos+block_width-1) = block;
    I = [marker; I];
    
    I = padarray(I, round(space/2/pixelSize * [1, 1]), 0, 'both');
    
    % 旋转图像
    if exist('angle', 'var') && ~isempty(angle)
        I_rotated = imrotate(I, angle, 'bilinear', 'loose'); % 使用 'loose' 以适应旋转后的图像尺寸
    else
        I_rotated = I;
    end
    
    % 保存图像
    imwrite(I_rotated, [bmpPath, prefix, suffix, '.bmp'], 'bmp');
    
    % 显示图像
    figure('Position', [0 0 500 402])
    imagesc([0 pixelSize * size(I_rotated, 2)], [0 pixelSize * size(I_rotated, 1)], I_rotated);
    colormap(bone)
    caxis([0 255])
    title({
        ['Eff area: ' num2str(sum(I_rotated > 0, "all") * pixelSize^2 / 1e6) ' mm^2'];
        ['Size: ' sprintf('%.1f', size(I_rotated, 2) * pixelSize), ' x ', sprintf('%.1f', size(I_rotated, 1) * pixelSize), ' um']
    })
    disp(['Saved: ', bmpPath, prefix, suffix, '.bmp'])
    % 可选保存.mat文件
    % save([bmpPath, prefix, suffix, '.mat'], 'patterns')
    % disp(['Saved: ', bmpPath, prefix, suffix, '.mat'])
end