%% 设置参数
addpath('.\function_bmp\')
% 前缀
prefix = '260527';
bmpPath = 'E:\xyp\BMP\'; 
% lp图案振幅
amp_list = [0.25];

% 0.5um 参数-DWL66-10mm or ML3-normal
suffix = '_gt_lp_0_2um';
% suffix = '_lp_1_0um';
% suffix = '_gt_N_0_2um';
pixel_size = 0.2; % in um
x_str = {'Pix = 0.2um'}; % 显示文字 上方 
y_str = {}; % 左侧
period_list = [1,  2,3,4,6,     8,10,16,60]; % LP图案 in um
x_list =      [20, 30,36,40,48, 56,60,64,180]; % LP图案 in um

% 0.5um 参数-DWL66-5mm镜头
% suffix = '_gt_lp_5mm_0_5um';
% pixel_size = 0.5; % in um
% x_str = {'Pix = 0.5um, Amp = 0.25'}; % 显示文字 上方  
% y_str = {}; % 左侧
% period_list = [ 1,  2,3,4,6,     8,10,16,60]; % LP图案 pixel: 0.5um
% x_list =      [20, 30,36,40,48, 56,60,64,180]; % LP图案 pixel: 0.5um

% LP图案旧参数
% period_list = [2,3,4,5,6,8,10,15,30,80]; % old list before 5/17/2022
% x_list =       [20,24,24,30,36,40,40,45,90,160];% old list before 5/17/2022

% 初始化
% 修改 init_cal_block 设置子图案尺寸等各种参数
DoeParm_gt = init_cal_block();
DoeParm_wave = init_cal_wav();
DoeParm_gt.pixelSize = pixel_size;
DoeParm_wave.pixelSize = pixel_size;
DoeParm_gt.prefix = prefix; DoeParm_gt.suffix = suffix;
DoeParm_wave.prefix = prefix; DoeParm_wave.suffix = suffix;

% % DOE graytable blocks
I_gt = generate_GT(35,DoeParm_gt);

% % DOE wave blocks 
I_wav = generate_LP(period_list, x_list, amp_list, DoeParm_wave);

%% 保存多个N的gt
N_list = [20,35,65,80];
I_gt_N = {};
for N = N_list
    I_gt_N = [I_gt_N, generate_GT(N,DoeParm_gt)];
end
I = BMPSave(1,I_gt_N,DoeParm_gt,false);

%% 保存(单独lp)
DoeParm_wave.ySepSize = 50;
DoeParm_wave.bmpPath = bmpPath;
I = BMPSave_angle(1,{I_wav},DoeParm_wave,0);
%% 保存(旋转多个lp)
% 参数设置
num_patterns = 24;                      % 图形数量
angle_step = 360 / 24;       % 旋转角度间隔（45度）
radial_distance = 2400;                 % 图形与中心点的距离（可调，单位：像素）
initial_angle_offset = 0;               % 初始角度偏移量（根据需要调整，如90度）

% 获取原始图像尺寸
[orig_height, orig_width] = size(I_wav);

% 计算旋转后图像的最大尺寸，以确保旋转后不会裁剪
rotated_size = ceil(sqrt(orig_height^2 + orig_width^2));

% 定义画布大小（根据需要调整）
canvas_size = rotated_size + 2 * radial_distance + 100; % 加上边距
canvas = zeros(canvas_size, canvas_size, 'uint8');     % 黑色背景

% 中心点坐标
center_x = canvas_size / 2;
center_y = canvas_size / 2;

% 定义 pixelSize
pixelSize = DoeParm_wave.pixelSize;

% 循环生成每个旋转对称的图形
for k = 0:num_patterns-1
    angle = k * angle_step + initial_angle_offset;  % 当前旋转角度
    
    % 旋转图像
    I_rotated = imrotate(I_wav, -angle, 'bilinear', 'loose');
    
    % 确保旋转后的图像是 uint8 类型
    if ~isa(I_rotated, 'uint8')
        I_rotated = uint8(I_rotated);
    end
    
    % 获取旋转后图像尺寸
    [rot_height, rot_width] = size(I_rotated);
    
    % 计算平移距离（沿旋转角度方向）
    shift_x = radial_distance * cosd(angle);
    shift_y = radial_distance * sind(angle);
    
    % 计算放置图像的左上角位置
    top_left_x = round(center_x + shift_x - rot_width / 2);
    top_left_y = round(center_y + shift_y - rot_height / 2);
    
    % 检查是否超出画布边界
    if top_left_x < 1 || top_left_y < 1 || (top_left_x + rot_width -1) > canvas_size || (top_left_y + rot_height -1) > canvas_size
        error('图像超出画布边界，请调整 radial_distance 或画布大小。');
    end
    
    % 将旋转后的图像叠加到画布上
    % 假设白色（255）为图案，黑色（0）为背景
    % 使用 max 确保图形叠加时保持图案的亮度
    canvas_part = canvas(top_left_y:top_left_y+rot_height-1, top_left_x:top_left_x+rot_width-1);
    canvas_part = max(canvas_part, I_rotated);
    canvas(top_left_y:top_left_y+rot_height-1, top_left_x:top_left_x+rot_width-1) = canvas_part;
end

% 保存合成后的图像
% prefix = DoeParm_wave.prefix;
% suffix = DoeParm_wave.suffix;
% bmpPath = DoeParm_wave.bmpPath;

% 确保保存路径存在
if ~exist(bmpPath, 'dir')
    mkdir(bmpPath);
end

% 使用 fullfile 构建文件路径
full_file_path = fullfile(bmpPath, [prefix, suffix, '_rotated_symmetry.bmp']);
disp(['Saving to: ', full_file_path]);

try
    imwrite(canvas, full_file_path, 'bmp');
    disp(['Saved: ', full_file_path]);
catch ME
    disp(['Failed to save image: ', ME.message]);
end

% 显示合成后的图像
figure('Position', [0 0 600 600])
imagesc([0 pixel_size * size(canvas, 2)], [0 pixel_size * size(canvas, 1)], canvas);
colormap(bone)
caxis([0 255])
title({
    ['Eff area: ' num2str(sum(canvas > 0, "all") * pixel_size^2 / 1e6) ' mm^2'];
    ['Size: ' sprintf('%.1f', size(canvas, 2) * pixel_size), ' x ', sprintf('%.1f', size(canvas, 1) * pixel_size), ' um']
})
disp(['Saved: ', full_file_path])
%% 保存gt
DoeParm_gt.ySepSize = 50;
DoeParm_gt.bmpPath = bmpPath;
DoeParm_gt.prefix = '0528';
DoeParm_gt.suffix = '_gt80_0_2um';
I = BMPSave(1,{I_gt},DoeParm_gt,false);
%% 保存gt+lp
DoeParm_gt.ySepSize = 20;
DoeParm_gt.bmpPath = bmpPath;
DoeParm_gt.prefix = '0528';
DoeParm_gt.suffix = '_gtlp_0_2um';
I = BMPSave(2,{double(I_gt),double(I_wav)},DoeParm_gt,false);
%% 读取
% I = imread([DoeParm_wave.bmpPath,DoeParm_wave.prefix,DoeParm_wave.suffix,'.bmp']);
% imshow(I)